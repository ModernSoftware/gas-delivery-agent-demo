"""Portable image verification and in-place recovery, without Docker or AWS."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


host = module('host', ROOT / 'deploy/host.py')
cloud = module('cloud', ROOT / 'scripts/cloud.py')
TAG = 'gas-test:rehearsal'
BUILD_ID = 'sha256:' + 'a' * 64
LAYER_ID = 'sha256:' + 'b' * 64
CONFIG = json.dumps({'os': 'linux', 'architecture': 'amd64',
                     'rootfs': {'type': 'layers', 'diff_ids': [LAYER_ID]}}).encode()
CONFIG_ID = 'sha256:' + hashlib.sha256(CONFIG).hexdigest()


def tar(path, entries):
    with tarfile.open(path, 'w:gz' if path.suffix == '.gz' else 'w:') as archive:
        for name, data in entries:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


def image_archive(path, style='oci', mutate=None):
    config_path = 'blobs/sha256/' + CONFIG_ID[7:] if style == 'oci' else CONFIG_ID[7:] + '.json'
    entries = [('manifest.json', json.dumps([{'Config': config_path, 'RepoTags': [TAG],
                                            'Layers': ['layer.tar']}]).encode()),
               (config_path, CONFIG), ('layer.tar', b'layer')]
    if mutate:
        mutate(entries)
    tar(path, entries)


def inspected(image_id=CONFIG_ID):
    return {'Id': image_id, 'Os': 'linux', 'Architecture': 'amd64',
            'RootFS': {'Type': 'layers', 'Layers': [LAYER_ID]}}


def fixture(root):
    image_archive(root / 'images.tar')
    (root / 'compose').write_text('synthetic compose')
    evidence = {'imageIds': {TAG: BUILD_ID},
                'imagesArchiveSha256': host.file_sha(root / 'images.tar'),
                'composeSha256': host.file_sha(root / 'compose')}
    (root / 'evidence.json').write_text(json.dumps(evidence))
    return evidence


class ImageTests(unittest.TestCase):
    def test_classic_and_oci_layouts_have_the_same_config_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'images.tar'
            for style in ['classic', 'oci']:
                image_archive(path, style)
                identity = host.archive_identities(path, [TAG])[TAG]
                self.assertEqual(identity['configId'], CONFIG_ID)
                self.assertNotEqual(BUILD_ID, CONFIG_ID)
                for image_id in [BUILD_ID, CONFIG_ID]:
                    host.verify_inspected_image(inspected(image_id), identity, BUILD_ID)
                for change in [{'Id': 'sha256:' + 'c'*64}, {'Architecture': 'arm64'},
                               {'Os': 'windows'}, {'RootFS': {'Type': 'layers', 'Layers': []}}]:
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        host.verify_inspected_image({**inspected(), **change}, identity, BUILD_ID)

    def test_ambiguous_missing_and_unsafe_metadata_is_rejected(self):
        def duplicate_tag(entries):
            manifest = json.loads(entries[0][1])
            entries[0] = ('manifest.json', json.dumps(manifest * 2).encode())

        changes = [lambda e: e.append(e[0]), duplicate_tag,
                   lambda e: e.pop(), lambda e: e.append(('../escape', b'x')),
                   lambda e: e.__setitem__(1, (e[1][0], CONFIG.replace(b'amd64', b'arm64')))]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'images.tar'
            for change in changes:
                image_archive(path, mutate=change)
                with self.assertRaises(ValueError):
                    host.archive_identities(path, [TAG])
            image_archive(path)
            with self.assertRaises(ValueError):
                host.archive_identities(path, ['missing:tag'])

    def test_checksum_failure_precedes_docker_and_retains_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixture(root)
            before = (root / 'evidence.json').read_bytes()
            with (root / 'images.tar').open('ab') as stream:
                stream.write(b'corruption')
            with patch.object(host, 'ROOT', root), patch.object(host, 'run') as run:
                with self.assertRaises(ValueError):
                    host.verified_images()
                run.assert_not_called()
                self.assertEqual(host.STAGE, 'artifact-checksums')
            self.assertEqual((root / 'evidence.json').read_bytes(), before)

    def test_old_evidence_accepts_loaded_config_id_but_never_updates_expected_ids(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            evidence = fixture(root)
            before = (root / 'evidence.json').read_bytes()
            with patch.object(host, 'ROOT', root), patch.object(host, 'run') as run:
                run.return_value.stdout = json.dumps([inspected()])
                host.verified_images(load=False)
                self.assertEqual(run.call_count, 1)
            self.assertEqual((root / 'evidence.json').read_bytes(), before)
            evidence['imageConfigIds'] = {TAG: BUILD_ID}
            (root / 'evidence.json').write_text(json.dumps(evidence))
            with patch.object(host, 'ROOT', root), patch.object(host, 'run') as run:
                with self.assertRaises(ValueError):
                    host.verified_images()
                run.assert_not_called()


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.local, self.remote = self.root / 'local', self.root / 'remote'
        self.local.mkdir()
        self.remote.mkdir()
        self.config = {'name': 'gas-test', 'region': 'us-east-1', 'hostname': 'gas.example.com'}
        old = b'# original deployed bootstrap\n'
        tar(self.local / 'bundle.tar.gz', [('host.py', old)])
        bundle_sha = host.file_sha(self.local / 'bundle.tar.gz')
        self.outputs = {k: {'value': v} for k, v in {
            'instance_id': 'i-' + '1'*17, 'bundle_sha256': bundle_sha,
            'mcp_url': 'https://gas.example.com/mcp', 'external_secret_parameter': '/gas-test/runtime'}.items()}
        (self.local / 'aws-outputs.json').write_text(json.dumps(self.outputs))
        (self.remote / 'bundle.tar.gz').write_bytes((self.local / 'bundle.tar.gz').read_bytes())
        (self.remote / 'host.py').write_bytes(old)
        fixture(self.remote)

    def generate(self, source_root=ROOT):
        with patch.object(cloud, 'ROOT', source_root), patch.object(cloud, 'OUT', self.local), \
                patch.object(cloud, 'configuration', return_value=self.config), patch.object(cloud, 'run') as run, \
                contextlib.redirect_stdout(io.StringIO()):
            cloud.recovery()
            run.assert_not_called()
        return json.loads((self.local / 'recover-host.json').read_text())

    def test_generation_is_offline_and_refuses_a_different_bundle_or_instance(self):
        payload = self.generate()
        self.assertEqual(payload['InstanceIds'], [self.outputs['instance_id']['value']])
        self.assertEqual(payload['DocumentName'], 'AWS-RunShellScript')
        script = payload['Parameters']['commands'][0]
        self.assertIn('--verify-images-only', script)
        self.assertNotIn('get-parameter', script)
        self.assertNotIn('terraform', script)
        self.assertNotIn('docker pull', script)
        (self.local / 'bundle.tar.gz').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.generate()

    @unittest.skipIf(os.name == 'nt', 'SSM shell runs on Linux')
    def test_recovery_checks_before_replacing_and_is_repeatable(self):
        # Execute the generated shell against a fake host with deterministic
        # Docker inspection and systemctl; no credentials or network access.
        source = self.root / 'source'
        (source / 'deploy').mkdir(parents=True)
        code = (ROOT / 'deploy/host.py').read_text().replace(
            "Path('/opt/gas')", 'Path(' + repr(str(self.remote)) + ')')
        (source / 'deploy/host.py').write_text(code)
        self.generate(source)
        script = (self.local / 'recover-host.sh').read_text().replace('/opt/gas', str(self.remote))
        binaries = self.root / 'bin'
        binaries.mkdir()
        (binaries / 'docker').write_text('#!/bin/sh\nprintf \'%s\\n\' \'' + json.dumps([inspected()]) + '\'\n')
        (binaries / 'systemctl').write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "' + str(self.root / 'calls') + '"\n')
        for executable in binaries.iterdir():
            executable.chmod(0o755)
        env = {**os.environ, 'PATH': str(binaries) + os.pathsep + os.environ['PATH']}
        original = (self.remote / 'host.py').read_bytes()
        archive = (self.remote / 'images.tar').read_bytes()
        (self.remote / 'images.tar').write_bytes(archive + b'tamper')
        failure = subprocess.run(['sh', '-c', script], env=env, capture_output=True, text=True)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn('artifact-checksums', failure.stderr)
        self.assertEqual((self.remote / 'host.py').read_bytes(), original)
        self.assertFalse((self.root / 'calls').exists())
        (self.remote / 'images.tar').write_bytes(archive)
        for _ in range(2):
            success = subprocess.run(['sh', '-c', script], env=env, capture_output=True, text=True)
            self.assertEqual(success.returncode, 0, success.stderr)
            self.assertEqual((self.remote / 'host.before-recovery.py').read_bytes(), original)
        self.assertEqual((self.remote / 'host.py').read_text(), code)
        self.assertEqual((self.root / 'calls').read_text().count('restart gas-demo.service'), 2)


if __name__ == '__main__':
    unittest.main()
