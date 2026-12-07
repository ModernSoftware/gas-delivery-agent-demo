"""Root-only bootstrap on the disposable EC2 host. No credentials in logs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('/opt/gas')


def run(args, **kwargs):
    return subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def compose(*args, **kwargs):
    return run([str(ROOT / 'compose'), '-f', str(ROOT / 'compose.yaml'), *args], **kwargs)


def main(region, parameter):
    os.umask(0o077)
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
    evidence = json.loads((ROOT / 'evidence.json').read_text())
    for name, expected in [('compose', evidence['composeSha256']), ('images.tar', evidence['imagesArchiveSha256'])]:
        with (ROOT / name).open('rb') as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError('Artifact checksum mismatch')
    run(['docker', 'load', '-i', str(ROOT / 'images.tar')], stdout=subprocess.DEVNULL)
    for tag, expected in evidence['imageIds'].items():
        actual = run(['docker', 'image', 'inspect', '--format', '{{.Id}}', tag], stdout=subprocess.PIPE, text=True).stdout.strip()
        if actual != expected:
            raise ValueError('Image identity mismatch')
    compose('up', '-d', '--wait', '--wait-timeout', '180', 'db')
    with (ROOT / 'init.sql').open('rb') as stream:
        compose('exec', '-T', 'db', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-U', 'demo', '-d',
                'gas_delivery_demo', stdin=stream, stdout=subprocess.DEVNULL)
    compose('up', '-d', 'mcp', 'proxy')
    print('Gas rehearsal containers started. Verify HTTPS and authenticated calls before acceptance.')


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except Exception:
        sys.exit('Gas bootstrap failed. Inspect non-secret container diagnostics; runtime data was preserved.')
