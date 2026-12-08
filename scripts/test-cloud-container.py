"""Linux CI only: actual exported image plus private PostgreSQL, no AWS or inference."""
import json
import importlib.util
from pathlib import Path
import shutil
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / '.cloud/bundle'


def compose(*args, **kwargs):
    return subprocess.run(['docker', 'compose', '-f', str(BUNDLE / 'compose.yaml'), *args],
                          cwd=BUNDLE, check=True, **kwargs)


try:
    spec = importlib.util.spec_from_file_location('gas_host', BUNDLE / 'host.py')
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    host.ROOT = BUNDLE
    # Exercise the exact EC2 verification, including docker load. CI builds with
    # containerd and loads into the classic store, as Docker Desktop -> AL2023 does.
    host.verified_images()
    runtime = BUNDLE / 'runtime'
    runtime.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / '.cloud/secrets.json', runtime / 'secrets.json')
    shutil.copyfile(ROOT / '.cloud/jwt.json', runtime / 'jwt.json')
    secret = json.loads((runtime / 'secrets.json').read_text())
    (runtime / 'database-password').write_text(secret['databasePassword'])
    for path in runtime.iterdir():
        path.chmod(0o444)
    compose('config', '--quiet')
    compose('up', '-d', '--wait', '--wait-timeout', '90', 'db')
    with (BUNDLE / 'init.sql').open('rb') as stream:
        compose('exec', '-T', 'db', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-U', 'demo', '-d', 'gas_delivery_demo', stdin=stream)
    compose('run', '--rm', '--entrypoint', 'node', '-v',
            str(ROOT / 'tests/support/cloud-container-smoke.mjs') + ':/tmp/smoke.mjs:ro', 'mcp', '/tmp/smoke.mjs')
    compose('restart', 'db')
    compose('up', '-d', '--wait', '--wait-timeout', '90', 'db')
    result = compose('exec', '-T', 'db', 'psql', '-At', '-U', 'demo', '-d', 'gas_delivery_demo', '-c',
        'SELECT count(*) FROM gas_demo.order_requests', stdout=subprocess.PIPE, text=True)
    assert result.stdout.strip() == '1', 'Order must survive database restart'
    # Publish raw HTTP to loopback ONLY for CI; the AWS configuration has no such binding.
    compose('run', '-d', '--name', 'gas-cloud-http-test', '-p', '127.0.0.1:18081:8081', 'mcp')
    for attempt in range(40):
        try:
            request = urllib.request.Request('http://127.0.0.1:18081/mcp', headers={'Host': 'gas.example.com'})
            urllib.request.urlopen(request, timeout=2)
            raise AssertionError('Anonymous MCP must not be accepted')
        except urllib.error.HTTPError as error:
            assert error.code == 401
            assert 'https://gas.example.com/.well-known/oauth-protected-resource/mcp' in error.headers['WWW-Authenticate']
            break
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    else:
        raise AssertionError('MCP image did not start')
    print('PASS: container restart durability and fail-closed HTTP boundary.')
finally:
    subprocess.run(['docker', 'rm', '-f', 'gas-cloud-http-test'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    compose('down', '--volumes', '--remove-orphans')
