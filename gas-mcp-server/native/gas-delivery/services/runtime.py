"""Explicit local/private-container database boundary, shared by worker and operator."""
import os
import re
from urllib.parse import urlsplit


def runtime_mode():
    mode = os.environ.get('APP_ENV')
    if mode == 'local' or (mode == 'aws-demo' and os.environ.get('GAS_IDENTITY_MODE') == 'jwt'):
        return mode
    raise RuntimeError('Configura APP_ENV=local o aws-demo con identidad JWT.')


def database_url():
    mode = runtime_mode()
    value = os.environ.get('DATABASE_URL', '')
    try:
        url = urlsplit(value)
        valid = (url.scheme == 'postgresql' and url.path == '/gas_delivery_demo'
                 and not url.query and not url.fragment
                 and (url.hostname == '127.0.0.1' if mode == 'local' else
                      url.hostname == 'db' and url.port == 5432 and url.username == 'demo'
                      and re.fullmatch('[a-f0-9]{64}', url.password or '') is not None))
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError('La base no corresponde al entorno de demostración seleccionado.')
    return value
