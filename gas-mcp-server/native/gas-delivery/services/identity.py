"""Resolve the same trusted principal contract used by the Node worker."""
import os
from collections.abc import Mapping
from services.runtime import runtime_mode


class IdentityError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def identity_mode():
    runtime_mode()
    mode = os.environ.get('GAS_IDENTITY_MODE', 'local')
    if mode not in {'local', 'jwt'}:
        raise RuntimeError('Configura GAS_IDENTITY_MODE=local o jwt y APP_ENV=local.')
    return mode


def resolve_customer(connection, mode, fixed_customer, call):
    principal = call.principal
    if mode == 'local':
        if principal is not None:
            raise IdentityError('IDENTITY_MODE_MISMATCH', 'El servidor debe habilitar el modo de identidad JWT.')
        return fixed_customer
    if (not isinstance(principal, Mapping)
            or any(not isinstance(principal.get(k), str) or not 0 < len(principal[k]) <= 512
                   for k in ('issuer', 'subject'))
            or ('clientId' in principal and (not isinstance(principal['clientId'], str)
                or not 0 < len(principal['clientId']) <= 256))):
        raise IdentityError('IDENTITY_REQUIRED', 'Se requiere una identidad autenticada para esta consulta.')
    row = connection.execute('''
        SELECT customer_id FROM gas_demo.customer_identities
        WHERE issuer=%s AND subject=%s AND enabled
          AND (client_id IS NULL OR client_id=%s)
    ''', (principal['issuer'], principal['subject'], principal.get('clientId'))).fetchone()
    if row is None:
        raise IdentityError('IDENTITY_NOT_LINKED', 'La identidad autenticada no tiene acceso a un cliente de esta demostración.')
    return row['customer_id']
