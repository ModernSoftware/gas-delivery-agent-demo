// Identity comes only from MCPack's verified call context, never tool arguments.
export class IdentityError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

import { runtimeMode } from './runtime.mjs';

export function identityMode(env = process.env) {
  runtimeMode(env);
  const mode = env.GAS_IDENTITY_MODE ?? 'local';
  if (!['local', 'jwt'].includes(mode))
    throw new Error('Configura GAS_IDENTITY_MODE=local o jwt y APP_ENV=local para este laboratorio.');
  return mode;
}

export function checkedPrincipal(mode, call) {
  const principal = call?.principal;
  if (mode === 'local') {
    if (principal != null)
      throw new IdentityError('IDENTITY_MODE_MISMATCH', 'El servidor debe habilitar el modo de identidad JWT.');
    return null;
  }
  if (!principal || !['issuer', 'subject'].every(key => typeof principal[key] === 'string'
      && principal[key].length > 0 && principal[key].length <= 512)
      || (principal.clientId !== undefined && (typeof principal.clientId !== 'string'
          || !principal.clientId || principal.clientId.length > 256)))
    throw new IdentityError('IDENTITY_REQUIRED', 'Se requiere una identidad autenticada para esta consulta.');
  return principal;
}

export function createIdentityService(pool, env = process.env) {
  const mode = identityMode(env);
  const fixedCustomer = env.DEMO_CUSTOMER_ID;
  if (mode === 'local' && !/^customer-[a-e]$/.test(fixedCustomer ?? ''))
    throw new Error('Configura un cliente ficticio válido para el modo local.');

  return {
    async run(call, operation) {
      call.signal.throwIfAborted();
      let actor;
      try {
        const principal = checkedPrincipal(mode, call);
        if (mode === 'local') actor = { customerId: fixedCustomer };
        else {
          const { rows } = await pool.query(`
            SELECT customer_id FROM gas_demo.customer_identities
            WHERE issuer=$1 AND subject=$2 AND enabled
              AND (client_id IS NULL OR client_id=$3)
          `, [principal.issuer, principal.subject, principal.clientId ?? null]);
          if (rows.length !== 1)
            throw new IdentityError('IDENTITY_NOT_LINKED', 'La identidad autenticada no tiene acceso a un cliente de esta demostración.');
          actor = { customerId: rows[0].customer_id };
        }
      } catch (error) {
        if (!(error instanceof IdentityError)) throw error;
        const payload = { code: error.code, message: error.message };
        return { isError: true, structuredContent: payload, content: [{ type: 'text', text: JSON.stringify(payload) }] };
      }
      call.signal.throwIfAborted();
      return operation(Object.freeze(actor));
    }
  };
}
