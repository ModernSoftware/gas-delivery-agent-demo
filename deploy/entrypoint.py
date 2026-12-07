"""Container-only launcher. Runtime secrets are mounted, never baked into the image."""
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


def main():
    secrets = json.loads(Path('/run/gas/secrets.json').read_text())
    if set(secrets) != {'databasePassword', 'checkoutSecret'} or any(
            not isinstance(v, str) or not re.fullmatch('[a-f0-9]{64}', v) for v in secrets.values()):
        raise ValueError('Invalid runtime secret file')
    os.environ.update(APP_ENV='aws-demo', GAS_IDENTITY_MODE='jwt',
        DATABASE_URL='postgresql://demo:' + secrets['databasePassword'] + '@db:5432/gas_delivery_demo',
        CHECKOUT_SECRET=secrets['checkoutSecret'], CHECKOUT_PYTHON='/opt/venv/bin/python')
    os.environ.pop('DEMO_CUSTOMER_ID', None)
    pack = '/app/export/pack'
    if sys.argv[1:] == ['serve']:
        config = json.loads(Path('/run/gas/jwt.json').read_text())
        target = urlsplit(config['resource'])
        if (config['profile'] != 'cognito-access' or target.scheme != 'https' or not target.hostname
                or target.path != '/mcp' or target.port or target.username or target.password
                or target.query or target.fragment or config.get('allowInsecureLoopback', False)
                or config['requiredScopes'] != [config['resource'] + '/invoke']):
            raise ValueError('Cloud JWT configuration is invalid')
        args = ['node', '/app/export/node_modules/@modern-software/mcpack/dist/cli.js', 'serve',
                pack + '/mcpack.json', '--transport', 'http', '--host', '0.0.0.0', '--port', '8081',
                '--allow-host', target.hostname, '--jwt-config', '/run/gas/jwt.json']
    elif len(sys.argv) == 3 and sys.argv[1] == 'simulation' and sys.argv[2] in {
            'status', 'step', 'run', 'pause', 'resume'}:
        args = ['/opt/venv/bin/python', pack + '/services/dispatch.py', sys.argv[2]]
    elif len(sys.argv) == 4 and sys.argv[1] == 'bind':
        args = ['node', pack + '/cloud-operator.mjs', *sys.argv[1:]]
    else:
        raise ValueError('Use serve, simulation status|step|run|pause|resume, or bind SUB customer-a|customer-b')
    os.execvpe(args[0], args, os.environ)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('No se pudo iniciar el contenedor. Revisa la configuración y los archivos de runtime; no se muestran secretos.')
