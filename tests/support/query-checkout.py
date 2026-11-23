"""Independent SQL assertions for the disposable checkout test schema only."""
import json
import os
import re
import sys
import psycopg
from psycopg.rows import dict_row

schema = os.environ.get('CHECKOUT_TEST_SCHEMA', '')
if not re.fullmatch('checkout_test_[a-f0-9]{32}', schema):
    raise RuntimeError('A disposable checkout schema is required')
data = json.load(sys.stdin)
with psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row) as db:
    cursor = db.execute(data['sql'].replace('gas_demo', schema), data.get('params', []))
    print(json.dumps(cursor.fetchall() if cursor.description else [], default=str))
