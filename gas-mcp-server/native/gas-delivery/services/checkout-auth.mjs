import { createHash, createHmac } from 'node:crypto';

export const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

export function confirmationToken(secret, customerId, quoteId, quoteDigest, requestId) {
  if (!/^[a-f0-9]{64}$/.test(secret ?? ''))
    throw new Error('Configura CHECKOUT_SECRET con 32 bytes aleatorios en hexadecimal.');

  return createHmac('sha256', Buffer.from(secret, 'hex'))
    .update(JSON.stringify(['gas-checkout-v1', customerId, quoteId, quoteDigest, requestId]))
    .digest('hex');
}
