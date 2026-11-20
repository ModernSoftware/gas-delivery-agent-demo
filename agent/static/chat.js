const form = document.querySelector('#chat-form');
const question = document.querySelector('#question');
const send = document.querySelector('#send');
const reset = document.querySelector('#reset');
const retry = document.querySelector('#retry');
const messages = document.querySelector('#messages');
const status = document.querySelector('#status');
const suggestions = [...document.querySelectorAll('[data-question]')];
let csrf = '';
let ready = false;
let busy = false;

function controls() {
  question.disabled = !ready || busy;
  send.disabled = !ready || busy || !question.value.trim();
  reset.disabled = !ready || busy;
  for (const button of suggestions)
    button.disabled = !ready || busy;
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
  while (messages.children.length > 20)
    messages.firstElementChild.remove();
  messages.scrollTop = messages.scrollHeight;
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
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      ready = false;
      retry.hidden = false;
    }
    throw new Error(data.error || 'No se pudo completar la solicitud.');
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
    messages.replaceChildren();
    for (const message of data.messages)
      addMessage(message.role, message.text);
    if (!data.messages.length)
      addMessage('assistant', '¡Hola! Puedo ayudarte a consultar productos, cobertura y tus pedidos. Todo lo que verás pertenece a una demostración ficticia.');
    ready = true;
    status.textContent = `Hasta ${data.maxQuestions} preguntas por conversación. Reiniciar borra el historial del chat.`;
  } catch (error) {
    status.textContent = errorText(error);
    retry.hidden = false;
  } finally {
    controls();
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!ready || busy || !question.value.trim())
    return;
  const text = question.value.trim();
  busy = true;
  controls();
  addMessage('user', text);
  question.value = '';
  status.textContent = 'Consultando al asistente… Un modelo local puede tardar varios minutos. Puedes mantener esta ventana abierta.';
  try {
    const data = await api('/api/chat', { message: text });
    addMessage('assistant', data.reply);
    status.textContent = 'Consulta completada.';
  } catch (error) {
    status.textContent = errorText(error);
  } finally {
    busy = false;
    controls();
    if (ready)
      question.focus();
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
bootstrap();
