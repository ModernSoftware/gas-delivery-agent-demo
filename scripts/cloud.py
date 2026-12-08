"""Workshop 13 artifact preparation. AWS mutations are separate, explicit commands."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.cloud'


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def capture(args):
    return run(args, stdout=subprocess.PIPE, text=True).stdout.strip()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def host_module():
    spec = importlib.util.spec_from_file_location('gas_host', ROOT / 'deploy/host.py')
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    return host


def configuration(path):
    c = json.loads(Path(path).read_text(encoding='utf-8'))
    patterns = {'name': r'gas-[a-z0-9-]{1,24}', 'region': r'us-east-1', 'accountId': r'\d{12}',
        'hostname': r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',
        'hostedZoneId': r'Z[A-Z0-9]+', 'clientId': r'[a-z0-9]{1,128}',
        'sourceCommit': r'[a-f0-9]{40}', 'forgeVersion': r'\d+\.\d+\.\d+'}
    for key, pattern in patterns.items():
        if not isinstance(c.get(key), str) or not re.fullmatch(pattern, c[key]):
            raise ValueError('Complete rehearsal configuration: ' + key)
    if not re.fullmatch(r'https://cognito-idp\.us-east-1\.amazonaws\.com/us-east-1_[A-Za-z0-9]+', c.get('issuer', '')):
        raise ValueError('Use the existing us-east-1 Cognito issuer')
    domain = urlsplit(c.get('domain', ''))
    if (domain.scheme != 'https' or not domain.hostname or domain.path or domain.port
            or domain.username or domain.password or domain.query or domain.fragment
            or not re.fullmatch(r'https://[a-z0-9.-]+', c['domain'])):
        raise ValueError('Invalid Cognito domain')
    if type(c.get('stopAfterHours')) is not int or not 1 <= c['stopAfterHours'] <= 12:
        raise ValueError('Automatic stop must be between 1 and 12 hours')
    return c


def extract_export(archive, target):
    # Never extract symlinks, traversal paths, installed dependencies or local credentials.
    allowed_root = {'package.json', 'package-lock.json', 'README.md', 'jwt.example.json', '.gitignore'}
    with tarfile.open(archive, 'r:gz') as source:
        total = 0
        seen = set()
        for member in source.getmembers():
            p = PurePosixPath(member.name)
            if p.is_absolute() or '..' in p.parts or '\\' in member.name or member.issym() or member.islnk():
                raise ValueError('Unsafe path in exported archive')
            if member.isdir():
                continue
            if not member.isfile() or p.as_posix() in seen:
                raise ValueError('Unsupported or duplicate archive entry')
            seen.add(p.as_posix())
            if any(part in {'node_modules', '.venv', '.git', '__pycache__'} or part.startswith('.env')
                   for part in p.parts):
                raise ValueError('Export contains dependencies or environment files; export a clean pack')
            if (len(p.parts) == 1 and str(p) not in allowed_root) or (len(p.parts) > 1 and p.parts[0] != 'pack'):
                raise ValueError('Unexpected exported archive entry: ' + str(p))
            if p.suffix.lower() in {'.pem', '.key', '.p12', '.sqlite', '.db'} or p.name == 'jwt.json':
                raise ValueError('Export contains runtime data or credentials')
            total += member.size
            if total > 25 * 1024 * 1024:
                raise ValueError('Export exceeds the source-only archive limit')
            dest = target.joinpath(*p.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as stream, dest.open('wb') as output:
                shutil.copyfileobj(stream, output)
    required = ['package.json', 'package-lock.json', 'pack/package.json', 'pack/package-lock.json',
                'pack/requirements.txt', 'pack/mcpack.json', 'pack/services/runtime.mjs',
                'pack/services/runtime.py', 'pack/services/dispatch.py']
    if any(not (target / name).is_file() for name in required):
        raise ValueError('Incomplete/stale export: include peripheral files and Workshop 13 runtime helpers')
    root_package = json.loads((target / 'package.json').read_text())
    if root_package.get('dependencies', {}).get('@modern-software/mcpack') != '0.10.0':
        raise ValueError('This rehearsal requires the MCPack 0.10.0 export')
    manifest_path = target / 'pack/mcpack.json'
    manifest = json.loads(manifest_path.read_text())
    names = {tool['name'] for tool in manifest['tools']}
    if names != {'get_my_profile', 'get_order', 'list_my_orders', 'list_products',
                 'check_serviceability', 'quote_order', 'create_order', 'get_order_tracking'}:
        raise ValueError('Export must contain the eight workshop tools')
    for worker in manifest['workers'].values():
        module = PurePosixPath(worker['module'])
        if module.is_absolute() or '..' in module.parts or '\\' in worker['module']:
            raise ValueError('Worker module must stay inside the pack')
        if worker['runtime'] == 'python':
            worker['executable'] = '/opt/venv/bin/python'
    write_json(manifest_path, manifest)


def prepare(args):
    c = configuration(args.config)
    if c['sourceCommit'] != capture(['git', '-C', str(ROOT), 'rev-parse', 'HEAD']):
        raise ValueError('sourceCommit must match the checked-out gas repository')
    if OUT.exists():
        raise ValueError('.cloud already exists. Preserve its state/secrets; use a fresh worktree for another rehearsal')
    OUT.mkdir(mode=0o700)
    try:
        build = OUT / 'build'
        build.mkdir()
        extract_export(Path(args.export), build / 'export')
        for name in ('Dockerfile', 'entrypoint.py', 'operator.mjs'):
            shutil.copyfile(ROOT / 'deploy' / name, build / name)
        resource = 'https://' + c['hostname'] + '/mcp'
        write_json(OUT / 'config.json', c)
        write_json(OUT / 'jwt.json', {'profile': 'cognito-access', 'issuer': c['issuer'],
            'jwksUri': c['issuer'] + '/.well-known/jwks.json', 'resource': resource,
            'clientIds': [c['clientId']], 'requiredScopes': [resource + '/invoke'],
            'allowInsecureLoopback': False})
        write_json(OUT / 'browser.json', {'issuer': c['issuer'], 'domain': c['domain'],
            'clientId': c['clientId'], 'resource': resource, 'scope': resource + '/invoke',
            'origin': 'http://localhost:8080'})
        secret = {'databasePassword': secrets.token_hex(32), 'checkoutSecret': secrets.token_hex(32)}
        write_json(OUT / 'secrets.json', secret)
        (OUT / 'secrets.json').chmod(0o600)
        (OUT / 'agent.env').write_text('GAS_MCP_AUTH=none\nCHECKOUT_SECRET=' + secret['checkoutSecret'] + '\n')
        (OUT / 'agent.env').chmod(0o600)
        write_json(OUT / 'evidence.json', {'sourceCommit': c['sourceCommit'], 'forgeVersion': c['forgeVersion'],
            'exportSha256': sha(Path(args.export)), 'pythonExecutableAdapted': '/opt/venv/bin/python'})
    except Exception:
        shutil.rmtree(OUT)
        raise
    print('Prepared .cloud. No AWS resources created. Do not commit/share this directory.')


def build():
    c = configuration(OUT / 'config.json')
    evidence = json.loads((OUT / 'evidence.json').read_text())
    stage = OUT / 'bundle'
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    refs = {}
    for key, tag in {'node': 'node:22-bookworm-slim', 'python': 'python:3.12-slim-bookworm',
                     'postgres': 'postgres:17-bookworm', 'caddy': 'caddy:2-alpine', 'compose': 'docker:29-cli'}.items():
        run(['docker', 'pull', '--platform', 'linux/amd64', tag])
        refs[key] = json.loads(capture(['docker', 'image', 'inspect', tag]))[0]['RepoDigests'][0]
    tag = c['name'] + ':rehearsal'
    run(['docker', 'build', '--platform', 'linux/amd64', '--build-arg', 'NODE_IMAGE=' + refs['node'],
         '--build-arg', 'PYTHON_IMAGE=' + refs['python'], '-t', tag, str(OUT / 'build')])
    image_names = {'GAS_IMAGE': tag, 'POSTGRES_IMAGE': c['name'] + '-db:rehearsal',
                   'CADDY_IMAGE': c['name'] + '-proxy:rehearsal'}
    for key, ref in [('POSTGRES_IMAGE', refs['postgres']), ('CADDY_IMAGE', refs['caddy'])]:
        run(['docker', 'tag', ref, image_names[key]])
    evidence['baseImages'] = refs
    evidence['imageIds'] = {name: capture(['docker', 'image', 'inspect', '--format', '{{.Id}}', name])
                            for name in image_names.values()}
    container = capture(['docker', 'create', '--platform', 'linux/amd64', refs['compose']])
    try:
        run(['docker', 'cp', container + ':/usr/local/libexec/docker/cli-plugins/docker-compose', str(stage / 'compose')])
    finally:
        run(['docker', 'rm', container], stdout=subprocess.DEVNULL)
    (stage / 'compose').chmod(0o755)
    evidence['composeSha256'] = sha(stage / 'compose')
    run(['docker', 'save', '-o', str(stage / 'images.tar'), *image_names.values()])
    evidence['imagesArchiveSha256'] = sha(stage / 'images.tar')
    identities = host_module().archive_identities(stage / 'images.tar', image_names.values())
    evidence['imageConfigIds'] = {tag: value['configId'] for tag, value in identities.items()}
    write_json(stage / 'evidence.json', evidence)
    write_json(OUT / 'evidence.json', evidence)
    (stage / '.env').write_text(''.join(f'{k}={v}\n' for k, v in image_names.items()))
    (stage / 'init.sql').write_text(capture(['node', str(ROOT / 'scripts/cloud-sql.mjs')]) + '\n')
    shutil.copyfile(OUT / 'jwt.json', stage / 'jwt.json')
    shutil.copyfile(ROOT / 'deploy/compose.yaml', stage / 'compose.yaml')
    shutil.copyfile(ROOT / 'deploy/host.py', stage / 'host.py')
    (stage / 'Caddyfile').write_text(c['hostname'] + ''' {
    @mcp path /mcp /.well-known/oauth-protected-resource/mcp
    handle @mcp {
        request_body {
            max_size 1MB
        }
        reverse_proxy mcp:8081
    }
    handle {
        respond "Not found" 404
    }
}
''')
    with tarfile.open(OUT / 'bundle.tar.gz', 'w:gz') as archive:
        for path in sorted(stage.iterdir()):
            archive.add(path, arcname=path.name)
    write_json(OUT / 'terraform.tfvars.json', {'aws_account_id': c['accountId'], 'region': c['region'],
        'name': c['name'], 'hostname': c['hostname'], 'hosted_zone_id': c['hostedZoneId'],
        'bundle_path': (OUT / 'bundle.tar.gz').as_posix(), 'stop_after_hours': c['stopAfterHours']})
    print('Built image bundle. No AWS resources created. Review .cloud/evidence.json and Workshop 13 before apply.')


def aws_identity(c):
    account = capture(['aws', 'sts', 'get-caller-identity', '--query', 'Account', '--output', 'text'])
    if account != c['accountId']:
        raise ValueError('AWS account does not match the rehearsal configuration')


def secret_command(delete=False):
    c = configuration(OUT / 'config.json')
    aws_identity(c)
    parameter = '/' + c['name'] + '/runtime'
    if delete:
        # Caller runs this only after terraform destroy; never delete unrelated parameter paths.
        run(['aws', 'ssm', 'delete-parameter', '--region', c['region'], '--name', parameter])
    else:
        payload = {'Name': parameter, 'Type': 'SecureString', 'Tier': 'Standard',
                   'Value': (OUT / 'secrets.json').read_text(), 'Overwrite': False,
                   'Tags': [{'Key': 'Project', 'Value': c['name']}]}
        fd, name = tempfile.mkstemp(suffix='.json', dir=OUT)
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(payload, f)
            run(['aws', 'ssm', 'put-parameter', '--region', c['region'], '--cli-input-json',
                 'file://' + Path(name).as_posix()], stdout=subprocess.DEVNULL)
        finally:
            Path(name).unlink(missing_ok=True)
        print('Runtime secret stored as a Standard SecureString. No secret entered Terraform state.')


def recovery():
    """Generate a reviewable SSM command; do not call AWS or rebuild the bundle."""
    c = configuration(OUT / 'config.json')
    outputs = json.loads((OUT / 'aws-outputs.json').read_text())
    instance = outputs['instance_id']['value']
    expected_bundle = outputs['bundle_sha256']['value']
    if (not re.fullmatch(r'i-[a-f0-9]{17}', instance)
            or not re.fullmatch(r'[a-f0-9]{64}', expected_bundle)
            or outputs['mcp_url']['value'] != 'https://' + c['hostname'] + '/mcp'
            or outputs['external_secret_parameter']['value'] != '/' + c['name'] + '/runtime'
            or sha(OUT / 'bundle.tar.gz') != expected_bundle):
        raise ValueError('Recovery outputs must match the original deployed bundle and configuration')
    with tarfile.open(OUT / 'bundle.tar.gz', 'r:gz') as archive:
        old_host = archive.extractfile('host.py').read()
    host = (ROOT / 'deploy/host.py').read_bytes()
    old_sha = hashlib.sha256(old_host).hexdigest()
    new_sha = hashlib.sha256(host).hexdigest()
    encoded = base64.b64encode(host).decode('ascii')
    # The payload contains code and public hashes only. Verify before replacing
    # host.py, preserve the original, and leave images, evidence and secrets alone.
    script = f'''set -eu
cd /opt/gas
python3 - <<'PY'
import base64, hashlib, os
from pathlib import Path
os.umask(0o077)
def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()
if digest('bundle.tar.gz') != '{expected_bundle}':
    raise SystemExit('Recovery refused: different deployed bundle.')
if digest('host.py') not in {{'{old_sha}', '{new_sha}'}}:
    raise SystemExit('Recovery refused: host.py has other changes.')
data = base64.b64decode('{encoded}', validate=True)
if hashlib.sha256(data).hexdigest() != '{new_sha}':
    raise SystemExit('Recovery payload checksum mismatch.')
Path('host.recovery.py').write_bytes(data)
PY
python3 /opt/gas/host.recovery.py --verify-images-only
python3 - <<'PY'
from pathlib import Path
import os
os.umask(0o077)
backup = Path('host.before-recovery.py')
if not backup.exists():
    backup.write_bytes(Path('host.py').read_bytes())
Path('host.recovery.py').replace('host.py')
PY
systemctl restart gas-demo.service
systemctl status gas-demo.service --no-pager -l
'''
    with (OUT / 'recover-host.sh').open('w', encoding='utf-8', newline='\n') as stream:
        stream.write(script)
    write_json(OUT / 'recover-host.json', {'DocumentName': 'AWS-RunShellScript', 'InstanceIds': [instance],
        'Comment': 'Verify archived images and repair gas rehearsal bootstrap', 'TimeoutSeconds': 600,
        'Parameters': {'commands': [script], 'executionTimeout': ['600']}})
    print('Prepared .cloud/recover-host.sh and .cloud/recover-host.json; no AWS command was sent.')
    print('Review the script, then run:')
    print('aws ssm send-command --region ' + c['region'] +
          ' --cli-input-json file://.cloud/recover-host.json --query Command.CommandId --output text')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('prepare')
    p.add_argument('--export', required=True)
    p.add_argument('--config', required=True)
    for name in ('build', 'put-secret', 'delete-secret', 'recovery'):
        commands.add_parser(name)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args)
    elif args.command == 'build':
        build()
    elif args.command == 'recovery':
        recovery()
    else:
        secret_command(args.command == 'delete-secret')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Never include provider responses, subprocess input or credential-bearing URLs.
        raise SystemExit('Workshop 13 stopped (' + type(error).__name__ + '). Review the configuration and the preceding non-secret build output.') from None
