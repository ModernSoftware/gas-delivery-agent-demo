export function localConfig(env = process.env) {
  if (env.APP_ENV !== 'local')
    throw new Error('These commands require APP_ENV=local. Copy .env.example to .env first.');

  const customerId = env.DEMO_CUSTOMER_ID;

  if (!/^customer-[a-e]$/.test(customerId ?? ''))
    throw new Error('DEMO_CUSTOMER_ID must select customer-a through customer-e.');
  
  const port = Number(env.DB_PORT ?? '54329');
  
  if (!Number.isInteger(port) || port < 1024 || port > 65535)
    throw new Error('DB_PORT must be an integer between 1024 and 65535.');
  
  const url = new URL(env.DATABASE_URL ?? '');
  
  if (url.protocol !== 'postgresql:' || url.hostname !== '127.0.0.1' || Number(url.port) !== port || url.pathname !== '/gas_delivery_demo') {
    throw new Error('Local DATABASE_URL must target 127.0.0.1:DB_PORT/gas_delivery_demo.');
  }

  if (url.username !== 'demo' || url.password !== 'demo_local_only' || url.search || url.hash) {
    throw new Error('Use the documented synthetic local database credentials without extra URL options.');
  }
  
  return Object.freeze({ customerId, port });
}
