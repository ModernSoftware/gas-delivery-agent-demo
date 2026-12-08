import test from 'node:test';
import assert from 'node:assert/strict';
import { databaseUrl, runtimeMode } from '../gas-mcp-server/native/gas-delivery/services/runtime.mjs';
import { localConfig } from '../scripts/lib/local-config.mjs';

test('cloud runtime requires JWT and the isolated database service; local commands stay local', () => {
  const cloud = { APP_ENV: 'aws-demo', GAS_IDENTITY_MODE: 'jwt',
    DATABASE_URL: `postgresql://demo:${'a'.repeat(64)}@db:5432/gas_delivery_demo` };
  assert.equal(runtimeMode(cloud), 'aws-demo');
  assert.equal(databaseUrl(cloud), cloud.DATABASE_URL);
  assert.throws(() => localConfig(cloud));
  for (const changes of [{ GAS_IDENTITY_MODE: 'local' }, { GAS_IDENTITY_MODE: undefined },
    { APP_ENV: 'production' }, { DATABASE_URL: cloud.DATABASE_URL.replace('@db:', '@public.example:') },
    { DATABASE_URL: cloud.DATABASE_URL.replace(':5432/', ':5433/') },
    { DATABASE_URL: cloud.DATABASE_URL.replace('a'.repeat(64), 'demo_local_only') },
    { DATABASE_URL: cloud.DATABASE_URL + '?sslmode=disable' }])
    assert.throws(() => databaseUrl({ ...cloud, ...changes }));
  assert.equal(databaseUrl({ APP_ENV: 'local', DATABASE_URL: 'postgresql://demo:demo_local_only@127.0.0.1:54329/gas_delivery_demo' }),
    'postgresql://demo:demo_local_only@127.0.0.1:54329/gas_delivery_demo');
});
