"""Root-only bootstrap on the disposable EC2 host. No credentials in logs."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile

ROOT = Path('/opt/gas')
STAGE = 'startup'


def stage(name):
    global STAGE
    STAGE = name
    print('[Bootstrap] ' + name, flush=True)


def file_sha(path):
    # Amazon Linux's host Python can be 3.9 (before hashlib.file_digest).
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def archive_identities(path, tags):
    """Read canonical config IDs from docker save; never extract archive paths.

    Classic Docker uses this config digest as .Id. The containerd store uses
    a manifest/index digest instead. The complete archive is separately hashed.
    """
    wanted = set(tags)
    if not wanted:
        raise ValueError('No image tags')
    result = {}
    with tarfile.open(path, 'r:') as archive:
        members = {}
        for member in archive.getmembers():
            if member.isdir():
                continue
            name = PurePosixPath(member.name)
            if (name.is_absolute() or '..' in name.parts or '\\' in member.name
                    or not member.isfile() or name.as_posix() in members):
                raise ValueError('Unsafe or duplicate image archive member')
            members[name.as_posix()] = member

        def read_json(name):
            member = members.get(name)
            if member is None or not 0 < member.size <= 4 * 1024 * 1024:
                raise ValueError('Missing or oversized image metadata')
            with archive.extractfile(member) as stream:
                data = stream.read()
            return data, json.loads(data)

        _, manifest = read_json('manifest.json')
        if not isinstance(manifest, list):
            raise ValueError('Invalid Docker archive manifest')
        for entry in manifest:
            matches = wanted.intersection(entry.get('RepoTags') or [])
            if not matches:
                continue
            raw, config = read_json(entry['Config'])
            layers = config.get('rootfs', {}).get('diff_ids', [])
            archive_layers = entry.get('Layers', [])
            if (config.get('os') != 'linux' or config.get('architecture') != 'amd64'
                    or config.get('rootfs', {}).get('type') != 'layers'
                    or not isinstance(layers, list) or not layers
                    or any(not isinstance(x, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', x) for x in layers)
                    or len(layers) != len(archive_layers)
                    or any(x not in members for x in archive_layers)):
                raise ValueError('Invalid image platform or layers')
            identity = {'configId': 'sha256:' + hashlib.sha256(raw).hexdigest(),
                        'os': 'linux', 'architecture': 'amd64', 'layers': layers}
            for tag in matches:
                if tag in result:
                    raise ValueError('Ambiguous image tag in archive')
                result[tag] = identity
    if set(result) != wanted:
        raise ValueError('Image tag missing from archive')
    return result


def verify_inspected_image(image, identity, build_id):
    # Accept only the recorded build-store ID or the exact archived config ID.
    # An arbitrary mismatch is never accepted; platform and rootfs must agree too.
    if (not re.fullmatch(r'sha256:[a-f0-9]{64}', build_id)
            or image.get('Id') not in {build_id, identity['configId']}
            or image.get('Os') != identity['os']
            or image.get('Architecture') != identity['architecture']
            or image.get('RootFS', {}).get('Type') != 'layers'
            or image.get('RootFS', {}).get('Layers') != identity['layers']):
        raise ValueError('Loaded image does not match the verified archive')


def run(args, **kwargs):
    return subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def compose(*args, **kwargs):
    return run([str(ROOT / 'compose'), '-f', str(ROOT / 'compose.yaml'), *args], **kwargs)


def verified_images(load=True):
    stage('artifact-checksums')
    evidence = json.loads((ROOT / 'evidence.json').read_text())
    for name, expected in [('compose', evidence['composeSha256']), ('images.tar', evidence['imagesArchiveSha256'])]:
        if file_sha(ROOT / name) != expected:
            raise ValueError('Artifact checksum mismatch')
    stage('archive-image-metadata')
    identities = archive_identities(ROOT / 'images.tar', evidence['imageIds'])
    config_ids = {tag: value['configId'] for tag, value in identities.items()}
    if 'imageConfigIds' in evidence and evidence['imageConfigIds'] != config_ids:
        raise ValueError('Recorded config IDs do not match archive')
    if load:
        stage('docker-load')
        run(['docker', 'load', '-i', str(ROOT / 'images.tar')], stdout=subprocess.DEVNULL)
    stage('loaded-image-verification')
    for tag, identity in identities.items():
        image = json.loads(run(['docker', 'image', 'inspect', tag], stdout=subprocess.PIPE, text=True).stdout)[0]
        verify_inspected_image(image, identity, evidence['imageIds'][tag])
    print('Verified image archive, tags, config identities, platform and layers.', flush=True)


def main(region, parameter):
    os.umask(0o077)
    verified_images()
    stage('runtime-files')
    runtime = ROOT / 'runtime'
    runtime.mkdir(exist_ok=True)
    # Keep the same secret across restart. Rotation requires a separate migration plan.
    secret_file = runtime / 'secrets.json'
    if not secret_file.exists():
        result = run(['aws', 'ssm', 'get-parameter', '--region', region, '--name', parameter,
                      '--with-decryption', '--query', 'Parameter.Value', '--output', 'text'],
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        data = json.loads(result.stdout)
        secret_file.write_text(json.dumps(data))
        (runtime / 'database-password').write_text(data['databasePassword'])
    (runtime / 'jwt.json').write_bytes((ROOT / 'jwt.json').read_bytes())
    # Parent /opt/gas stays root-only on the host; mounted files are readable by non-root app UID.
    runtime.chmod(0o755)
    for path in runtime.iterdir():
        path.chmod(0o444)
    stage('database-start')
    compose('up', '-d', '--wait', '--wait-timeout', '180', 'db')
    stage('database-migrations')
    with (ROOT / 'init.sql').open('rb') as stream:
        compose('exec', '-T', 'db', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-U', 'demo', '-d',
                'gas_delivery_demo', stdin=stream, stdout=subprocess.DEVNULL)
    stage('application-start')
    compose('up', '-d', 'mcp', 'proxy')
    print('Gas rehearsal containers started. Verify HTTPS and authenticated calls before acceptance.')


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--verify-images-only']:
            verified_images(load=False)
        else:
            main(*sys.argv[1:])
    except Exception:
        sys.exit('Gas bootstrap failed at ' + STAGE + '. Runtime data was preserved; no internal error payload is shown.')
