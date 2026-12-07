"""Test-only driver for the schema-rewritten simulation copy; not exported."""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

import psycopg
from psycopg.rows import dict_row

path = Path(os.environ['GAS_DISPATCH_MODULE']).resolve()
schema = os.environ.get('CHECKOUT_TEST_SCHEMA', '')
if (not re.fullmatch('checkout_test_[a-f0-9]{32}', schema)
        or not path.parent.parent.name.startswith('.mcpack-test-')):
    raise RuntimeError('Disposable simulation required')
spec = importlib.util.spec_from_file_location('simulation_under_test', path)
sys.path.insert(0, str(path.parent))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
data = json.load(sys.stdin)
with psycopg.connect(module.local_database(), autocommit=True, row_factory=dict_row) as db:
    if data['command'] == 'step':
        for _ in range(data.get('count', 1)):
            module.advance(db, manual=True)
    elif data['command'] in {'pause', 'resume'}:
        module.set_paused(db, data['command'] == 'pause')
    elif data['command'] == 'automatic':
        module.advance(db)
    else:
        raise ValueError('Unknown test operation')
print('ok')
