const form = document.querySelector('#chat-form');
const question = document.querySelector('#question');
const send = document.querySelector('#send');
const reset = document.querySelector('#reset');
const retry = document.querySelector('#retry');
const messages = document.querySelector('#messages');
const thread = document.querySelector('#thread');
const status = document.querySelector('#status');
const suggestions = [...document.querySelectorAll('[data-question]')];
let csrf = '';
let ready = false;
let busy = false;
let checkoutEnabled = false;
let trackingEnabled = false;
let checkout = null;
let sessionEnded = false;
const card = document.querySelector('#checkout');
const receiptToggle = document.querySelector('#receipt-toggle');
const reviewCheckout = document.querySelector('#review-checkout');
const checkoutBody = document.querySelector('#checkout-body');
const confirmOrder = document.querySelector('#confirm-order');
const discardQuote = document.querySelector('#discard-quote');
const quoteExpired = () => checkout?.state === 'expired' || (checkout?.state === 'quoted' && Date.parse(checkout.quote.expiresAt) <= Date.now());

function controls() {
  const waiting = checkout?.state === 'submitted';
  question.disabled = !ready || busy || waiting;
  send.disabled = !ready || busy || waiting || !question.value.trim();
  reset.disabled = !ready || busy || waiting;
  for (const button of suggestions)
    button.disabled = !ready || busy || waiting;
  confirmOrder.disabled = !ready || busy || !checkout || (!waiting && quoteExpired());
  discardQuote.disabled = !ready || busy || waiting;
  reviewCheckout.disabled = !ready || busy;
  messages.setAttribute('aria-busy', String(busy));
}

function addMessage(role, text) {
  const article = document.createElement('article');
  article.className = 'message ' + (role === 'user' ? 'user' : 'assistant');
  const label = document.createElement('strong');
  label.textContent = role === 'user' ? 'Tú' : 'Asistente';
  const content = document.createElement('p');
  // Tool/model text is plain text, never HTML or executable Markdown.
  content.textContent = text;
  article.append(label, content);
  messages.append(article);
  // The review is part of the timeline, not a permanently docked panel.
  while (messages.querySelectorAll(':scope > .message').length > 20)
    messages.querySelector(':scope > .message').remove();
  thread.scrollTop = thread.scrollHeight;
}

async function api(path, payload) {
  const options = { credentials: 'same-origin', cache: 'no-store' };
  if (payload !== undefined) {
    options.method = 'POST';
    options.headers = { 'Content-Type': 'application/json', 'X-Demo-CSRF': csrf };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (sessionEnded) throw new Error('La sesión cambió. Vuelve al inicio.');
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      ready = false;
      retry.hidden = false;
    }
    if (data.loginRequired) {
      messages.querySelectorAll('.message').forEach(item => item.remove());
      document.querySelector('#customer').textContent = '';
      renderCheckout(null);
      document.querySelector('#session-bar').hidden = false;
      document.querySelector('#login').hidden = false;
      document.querySelector('#logout').hidden = true;
      document.querySelector('#session-name').textContent = 'La sesión terminó. Inicia sesión de nuevo.';
    }
    const error = new Error(data.error || 'No se pudo completar la solicitud.');
    error.checkout = data.checkout;
    throw error;
  }
  return data;
}

function errorText(error) {
  return error instanceof TypeError || error instanceof SyntaxError
    ? 'Se perdió la conexión. Comprueba que la web siga abierta en la terminal. No se reenvió la pregunta.'
    : error.message;
}

async function bootstrap() {
  ready = false;
  retry.hidden = true;
  controls();
  status.textContent = 'Conectando…';
  try {
    const data = await api('/api/session');
    csrf = data.csrf;
    document.querySelector('#customer').textContent = `${data.customer.displayName} · ${data.customer.customerNumber}`;
    document.querySelector('#cost').hidden = !data.paidInference;
    question.maxLength = data.maxQuestionChars;
    checkoutEnabled = data.checkoutEnabled;
    trackingEnabled = data.trackingEnabled;
    document.querySelector('#open-tracking').hidden = !trackingEnabled;
    document.querySelector('#quote-suggestion').hidden = !checkoutEnabled;
    document.querySelector('#chat-notice').textContent = checkoutEnabled
      ? 'Datos ficticios. Cotizar no crea pedidos. Solo el botón de confirmación los envía; escribir sí en el chat no confirma.'
      : 'Solo consultas con datos ficticios. La identidad la selecciona el servidor; escribir otro número de cliente no la cambia.';
    renderCheckout(data.checkout);
    messages.replaceChildren();
    for (const message of data.messages) {
      addMessage(message.role, message.text);
      if (checkout && message.reviewId === checkout.reviewId)
        messages.append(card);
    }
    // The matching chat turn can have aged out or been lost on backend restart.
    // Keep a recoverable review accessible without pretending it is a new reply.
    if (!messages.contains(card)) messages.prepend(card);
    if (!data.messages.length)
      addMessage('assistant', checkoutEnabled
        ? '¡Hola! Puedo consultar productos, cobertura y tus pedidos, y preparar una cotización. Indica qué necesitas y cuántas unidades. Tú revisas y confirmas con el botón.'
        : '¡Hola! Puedo ayudarte a consultar productos, cobertura y tus pedidos. Todo lo que verás pertenece a una demostración ficticia.');
    ready = true;
    status.textContent = `Hasta ${data.maxQuestions} preguntas por conversación. Reiniciar borra el historial del chat.`;
  } catch (error) {
    status.textContent = errorText(error);
    retry.hidden = false;
  } finally {
    controls();
    thread.scrollTop = thread.scrollHeight;
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!ready || busy || !question.value.trim())
    return;
  const text = question.value.trim();
  const previousReview = checkout?.reviewId;
  if (checkout?.state === 'done') setReceiptExpanded(false);
  busy = true;
  controls();
  addMessage('user', text);
  question.value = '';
  status.textContent = 'Consultando al asistente… Un modelo local puede tardar varios minutos. Puedes mantener esta ventana abierta.';
  try {
    const data = await api('/api/chat', { message: text });
    if (sessionEnded) return;
    addMessage('assistant', data.reply);
    renderCheckout(data.checkout, { collapseReceipt: true });
    thread.scrollTop = thread.scrollHeight;
    status.textContent = 'Consulta completada.';
  } catch (error) {
    status.textContent = errorText(error);
  } finally {
    busy = false;
    controls();
    if (ready && checkout && checkout.reviewId !== previousReview) {
      showCheckout();
    } else if (ready)
      question.focus({ preventScroll: true });
  }
});

reset.addEventListener('click', async () => {
  if (!ready || busy)
    return;
  busy = true;
  controls();
  try {
    await api('/api/reset', {});
    question.value = '';
    await bootstrap();
    status.textContent = 'Conversación reiniciada. Tus pedidos guardados no se modificaron.';
  } catch (error) {
    status.textContent = errorText(error);
  } finally {
    busy = false;
    controls();
    if (ready)
      question.focus();
  }
});

for (const button of suggestions) {
  button.addEventListener('click', () => {
    question.value = button.dataset.question;
    controls();
    question.focus();
  });
}

question.addEventListener('input', controls);
question.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && window.parent !== window)
    window.parent.postMessage('close-gas-chat', location.origin);
});
retry.addEventListener('click', bootstrap);
window.addEventListener('gas-session-ended', () => {
  sessionEnded = true;
  ready = false;
  messages.querySelectorAll('.message').forEach(item => item.remove());
  renderCheckout(null);
  document.querySelector('#customer').textContent = '';
  controls();
});
function setReceiptExpanded(expanded) {
  checkoutBody.hidden = checkout?.state === 'done' && !expanded;
  receiptToggle.setAttribute('aria-expanded', String(expanded));
  receiptToggle.textContent = expanded ? 'Ocultar detalles del pedido' : 'Ver detalles del pedido';
}

function showCheckout() {
  if (!checkout) return;
  card.focus({ preventScroll: true });
  card.scrollIntoView({ block: 'end' });
}

function renderCheckout(value, { collapseReceipt = false } = {}) {
  const previousReview = checkout?.reviewId;
  const previousState = checkout?.state;
  checkout = value || null;
  card.hidden = !checkout;
  const trackingLink = document.querySelector('#receipt-tracking');
  trackingLink.hidden = !trackingEnabled || checkout?.state !== 'done';
  if (!trackingLink.hidden) trackingLink.href = '/tracking?reference=' + encodeURIComponent(checkout.receipt.id);
  reviewCheckout.hidden = !checkout || !['quoted', 'expired', 'submitted'].includes(checkout.state);
  if (!checkout) return;
  if (previousReview !== checkout.reviewId) messages.append(card);
  reviewCheckout.textContent = checkout.state === 'submitted'
    ? 'Revisar solicitud por recuperar' : 'Revisar cotización pendiente';
  receiptToggle.hidden = checkout.state !== 'done';
  if (collapseReceipt || previousReview !== checkout.reviewId || previousState !== checkout.state)
    setReceiptExpanded(false);
  const q = checkout.quote;
  const details = document.querySelector('#checkout-details');
  details.replaceChildren();
  const money = value => `UYU ${(value / 100).toLocaleString('es-UY', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const line = (text, className) => {
    const p = document.createElement('p'); p.textContent = text;
    if (className) p.className = className;
    details.append(p);
  };
  line(`Entrega: ${q.address.label} [${q.address.id}] · ${q.zone.name}.`);
  for (const item of q.items)
    line(`${item.quantity} × ${item.productName} [${item.sku}]: ${money(item.lineTotalMinor)}.`);
  line(`Productos: ${money(q.subtotalMinor)} · envío: ${money(q.deliveryFeeMinor)}.`);
  line('Pago en efectivo al entregar. No se cobra dinero en línea.');
  if (checkout.state !== 'done')
    line(`Vence: ${new Date(q.expiresAt).toLocaleString('es-UY', { timeZone: 'America/Montevideo' })} (Montevideo, reloj real).`);
  document.querySelector('#checkout-total').textContent = `Total: ${money(q.totalMinor)}`;
  const receipt = document.querySelector('#checkout-receipt');
  receipt.hidden = checkout.state !== 'done';
  receipt.textContent = checkout.state === 'done'
    ? `Pedido ${checkout.receipt.id} · seguimiento ${checkout.receipt.trackingNumber}.` : '';
  const title = document.querySelector('#checkout-title');
  title.textContent = checkout.state === 'done' ? 'Pedido ficticio registrado' : 'Revisa tu cotización';
  confirmOrder.hidden = !['quoted', 'expired', 'submitted'].includes(checkout.state);
  discardQuote.hidden = !['quoted', 'expired'].includes(checkout.state);
  confirmOrder.textContent = checkout.state === 'submitted' ? 'Recuperar solicitud confirmada' : 'Confirmar pedido ficticio';
  const status = document.querySelector('#checkout-status');
  if (checkout.state === 'done') {
    status.textContent = 'Solicitud registrada. Consulta el historial para ver su estado actual. No hay ETA ni GPS en vivo.';
  } else if (checkout.state === 'submitted') {
    status.textContent = 'El resultado aún no está confirmado. Recupera la misma solicitud antes de iniciar otra compra; se reutilizará su clave original.'
      + (checkout.error ? ' La recuperación encontró un error; revisa la configuración y el historial con el operador antes de volver a comprar.' : '');
  } else if (checkout.state === 'rejected') {
    status.textContent = checkout.error || 'No se pudo crear el pedido. Solicita una nueva cotización.';
  } else {
    status.textContent = quoteExpired() ? 'La cotización venció. Solicita una nueva.' : 'Revisa los detalles y el total antes de confirmar. Todavía no se reservó stock.';
  }
  controls();
}

async function checkoutAction(action) {
  if (!ready || busy || !checkout) return;
  busy = true; controls();
  status.textContent = action === 'confirm' ? 'Procesando la solicitud confirmada…' : 'Descartando la cotización…';
  try {
    const data = await api(`/api/checkout/${action}`, { reviewId: checkout.reviewId });
    renderCheckout(data.checkout);
    if (checkout) showCheckout();
    status.textContent = action === 'discard' ? 'Cotización descartada. No se creó ningún pedido.' : 'Resultado de la solicitud actualizado.';
  } catch (error) {
    if (error.checkout) renderCheckout(error.checkout);
    else {
      // Read local state only. Never automatically resend create_order after a lost response.
      try { const data = await api('/api/session'); csrf = data.csrf; renderCheckout(data.checkout); }
      catch { ready = false; retry.hidden = false; }
    }
    status.textContent = 'No se pudo completar la operación. ' + errorText(error);
  } finally {
    busy = false; controls();
  }
}
confirmOrder.addEventListener('click', () => checkoutAction('confirm'));
discardQuote.addEventListener('click', () => checkoutAction('discard'));
receiptToggle.addEventListener('click', () => setReceiptExpanded(receiptToggle.getAttribute('aria-expanded') !== 'true'));
reviewCheckout.addEventListener('click', showCheckout);
setInterval(() => {
  if (checkout && ['quoted', 'expired'].includes(checkout.state) && quoteExpired()) {
    document.querySelector('#checkout-status').textContent = 'La cotización venció. Solicita una nueva.';
    controls();
  }
}, 1000);
bootstrap();
