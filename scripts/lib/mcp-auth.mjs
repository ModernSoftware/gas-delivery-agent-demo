// Application authentication for the trusted CLI. Never exposed as an MCP tool.
export async function mcpFetch(url, env = process.env) {
  const mode = env.GAS_MCP_AUTH ?? 'none';
  if (mode === 'none') return (input, init) => fetch(input, { ...init, redirect: 'error' });
  if (mode !== 'client_credentials') throw new Error('Configura GAS_MCP_AUTH=none o client_credentials.');
  const values = ['MCPACK_TOKEN_URL', 'MCPACK_CLIENT_ID', 'MCPACK_CLIENT_SECRET', 'MCPACK_SCOPE'].map(key => env[key]);
  if (values.some(value => typeof value !== 'string' || !value || value.length > 4096 || /[\x00-\x1f\x7f]/.test(value))
      || (env.MCPACK_MCP_URL && env.MCPACK_MCP_URL !== url))
    throw new Error('Configura OAuth y un MCPACK_MCP_URL que coincida con --mcp-url; consulta Workshop 11.');
  const token = new URL(values[0]);
  if (token.protocol !== 'https:' && !(env.GAS_ALLOW_INSECURE_TOKEN_URL === '1' && token.protocol === 'http:'
      && ['localhost', '127.0.0.1', '[::1]'].includes(token.hostname)))
    throw new Error('Configura HTTPS para OAuth; HTTP solo se permite explícitamente en loopback.');
  // Pinned MCPack 0.10.0 ships this bounded, redirect-refusing client-credentials helper.
  const { createClientCredentialsFetch } = await import(new URL('../examples/jwt-lab/client-credentials.mjs',
    import.meta.resolve('@modern-software/mcpack')).href);
  return createClientCredentialsFetch({ mcpUrl: url, tokenUrl: values[0], clientId: values[1],
    clientSecret: values[2], scope: values[3], allowInsecureLoopback: true }).fetch;
}
