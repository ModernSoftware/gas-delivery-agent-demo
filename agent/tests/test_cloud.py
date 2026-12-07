"""No AWS calls: reject remote anonymous transport and keep user tokens endpoint-bound."""
from dataclasses import replace
import importlib.util
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'agent'))
from browser_oauth import BrowserConfig
from client import connect, DemoError
from endpoints import mcp_endpoint


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class CloudBoundaryTests(unittest.TestCase):
    def test_cloud_login_keeps_local_browser_origin_and_exact_resource(self):
        endpoint = 'https://gas.example.com/mcp'
        config = BrowserConfig('https://issuer.example/pool', 'https://login.example', 'browser-app',
                               endpoint, endpoint + '/invoke', 'http://localhost:8080')
        config.validate(endpoint, 8080)
        for changed in [replace(config, resource=endpoint + '?token=x'),
                        replace(config, origin='https://gas.example.com'),
                        replace(config, resource='http://gas.example.com/mcp'),
                        replace(config, scope='http://localhost:5180/mcp/invoke')]:
            with self.subTest(config=changed), self.assertRaises(ValueError):
                changed.validate(changed.resource, 8080)
        with self.assertRaises(ValueError):
            config.validate('https://other.example/mcp', 8080)
        with patch.dict(os.environ, {'GAS_MCP_AUTH': 'none'}), self.assertRaises(DemoError):
            connect(endpoint)

    def test_mcp_url_rejects_credentials_redirect_parameters_and_public_plaintext(self):
        for url in ['http://public.example/mcp', 'https://u:p@example.com/mcp',
                    'https://example.com/mcp?token=x', 'https://example.com/mcp#x',
                    'https://example.com/other', 'https://example.com\\@evil/mcp',
                    'https://example.com:0/mcp', ' https://example.com/mcp', 'https://localhost/mcp']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                mcp_endpoint(url)

    def test_python_cloud_guard_matches_node_and_dispatch(self):
        runtime = module(ROOT / 'gas-mcp-server/native/gas-delivery/services/runtime.py', 'cloud_runtime')
        env = {'APP_ENV': 'aws-demo', 'GAS_IDENTITY_MODE': 'jwt',
               'DATABASE_URL': 'postgresql://demo:' + 'a'*64 + '@db:5432/gas_delivery_demo'}
        with patch.dict(os.environ, env):
            self.assertEqual(runtime.database_url(), env['DATABASE_URL'])
        for changes in [{'GAS_IDENTITY_MODE': 'local'}, {'DATABASE_URL': env['DATABASE_URL'].replace('@db:', '@remote:')},
                        {'DATABASE_URL': env['DATABASE_URL'] + '?sslmode=disable'}]:
            with patch.dict(os.environ, {**env, **changes}), self.assertRaises(RuntimeError):
                runtime.database_url()

    def test_export_archive_rejects_traversal_symlinks_and_secret_files(self):
        cloud = module(ROOT / 'scripts/cloud.py', 'cloud_prepare')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, link in [('../escape', False), ('/escape', False), ('pack/link', True),
                               ('pack/.env', False), ('jwt.json', False), ('pack/local.key', False)]:
                with self.subTest(name=name):
                    archive = root / 'bad.tar.gz'
                    with tarfile.open(archive, 'w:gz') as tar:
                        item = tarfile.TarInfo(name)
                        if link:
                            item.type, item.linkname = tarfile.SYMTYPE, '/etc/passwd'
                        else:
                            item.size = 1
                        tar.addfile(item, None if link else io.BytesIO(b'x'))
                    with self.assertRaises(ValueError):
                        cloud.extract_export(archive, root / 'extract')
                    self.assertFalse((root / 'escape').exists())
