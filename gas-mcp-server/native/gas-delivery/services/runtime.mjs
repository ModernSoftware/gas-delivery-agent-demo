// The cloud lab uses a private Docker network, never an arbitrary remote database.
export function runtimeMode(env = process.env) {
  if (env.APP_ENV === 'local') return 'local';
  if (env.APP_ENV === 'aws-demo' && env.GAS_IDENTITY_MODE === 'jwt') return 'aws-demo';
  throw new Error('Configura APP_ENV=local o aws-demo con identidad JWT.');
}

export function databaseUrl(env = process.env) {
  const mode = runtimeMode(env);
  const value = env.DATABASE_URL ?? '';
  let url;
  try { url = new URL(value); } catch { throw new Error('Configura la base de demostración.'); }
  if (url.protocol !== 'postgresql:' || url.pathname !== '/gas_delivery_demo' || url.search || url.hash
      || (mode === 'local' ? url.hostname !== '127.0.0.1'
        : url.hostname !== 'db' || url.port !== '5432' || url.username !== 'demo'
          || !/^[a-f0-9]{64}$/.test(url.password)))
    throw new Error('La base no corresponde al entorno de demostración seleccionado.');
  return value;
}
