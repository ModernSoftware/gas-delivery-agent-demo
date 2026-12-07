const form = document.querySelector('#tracking-form');
const reference = document.querySelector('#reference');
const button = document.querySelector('#track');
const result = document.querySelector('#tracking-result');
const message = document.querySelector('#tracking-message');
const map = document.querySelector('#tracking-map');
const toggle = document.querySelector('#poll-toggle');
const replay = document.querySelector('#replay-route');
const replayLabel = document.querySelector('#replay-label');
const labels = { confirmed: 'Confirmado', assigned: 'Repartidor asignado', out_for_delivery: 'En reparto', delivered: 'Entregado', cancelled: 'Cancelado' };
let csrf = '', selected = '', generation = 0, timer, replayTimer, automatic = false, current = null;
let project, marker;
const date = value => new Date(value).toLocaleString('es-UY', { timeZone: 'America/Montevideo' });
const put = (selector, text) => { document.querySelector(selector).textContent = text; };

function element(name, attrs, text) {
  const item = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, String(value));
  if (text) item.textContent = text;
  map.append(item);
  return item;
}

function draw(delivery) {
  map.querySelectorAll(':scope > :not(title):not(desc)').forEach(node => node.remove());
  const ring = delivery.zone.coordinates[0].map(([longitude, latitude]) => ({ longitude, latitude }));
  const points = [...ring, ...delivery.route];
  const xs = points.map(p => p.longitude), ys = points.map(p => p.latitude);
  const xmin = Math.min(...xs) - .001, xmax = Math.max(...xs) + .001;
  const ymin = Math.min(...ys) - .001, ymax = Math.max(...ys) + .001;
  project = p => [40 + (p.longitude - xmin) / (xmax - xmin) * 560, 350 - (p.latitude - ymin) / (ymax - ymin) * 310];
  for (let i = 0; i < 5; i++) {
    const x = 40 + i * 140, y = 40 + i * 77.5;
    element('line', { x1: x, x2: x, y1: 40, y2: 350, class: 'map-grid' });
    element('line', { x1: 40, x2: 600, y1: y, y2: y, class: 'map-grid' });
  }
  element('polygon', { points: ring.map(p => project(p).join(',')).join(' '), class: 'map-zone' });
  element('polyline', { points: delivery.route.map(p => project(p).join(',')).join(' '), class: 'map-route' });
  const [dx, dy] = project(delivery.destination);
  element('circle', { cx: dx, cy: dy, r: 9, class: 'map-destination' });
  const [x, y] = project(delivery.position);
  marker = element('circle', { cx: x, cy: y, r: 8, class: 'map-driver', id: 'driver-position' });
  element('text', { x: 40, y: 380, class: 'map-axis' }, `Longitud ${xmin.toFixed(3)} a ${xmax.toFixed(3)} · Norte arriba`);
}

function stopReplay() {
  clearInterval(replayTimer);
  replayLabel.textContent = '';
}

function render(data) {
  current = data;
  result.hidden = false;
  put('#tracking-title', `${data.orderId} · ${labels[data.status]}`);
  put('#tracking-clock', `Reloj simulado: ${date(data.simulation.now)} (Montevideo). Paso ${data.simulation.tick}.`);
  put('#tracking-state', data.simulation.paused ? 'Simulación pausada por el operador.' : data.simulation.stale
    ? 'Datos desactualizados: no hay señal reciente del simulador. Se muestra la última posición guardada.'
    : 'Simulador activo. Actualización del mapa cada dos segundos.');
  document.querySelector('#tracking-map-panel').hidden = !data.delivery;
  if (data.delivery) {
    draw(data.delivery);
    put('#tracking-position', `${data.delivery.driver.name} · ${Math.round(data.delivery.progress * 100)}% · Última posición ficticia: ${data.delivery.position.latitude.toFixed(6)}, ${data.delivery.position.longitude.toFixed(6)}.`);
    put('#tracking-arrival', data.status === 'delivered' ? 'Entrega simulada completada.'
      : `Llegada programada: ${date(data.delivery.scheduledArrival)} (Montevideo); faltan ${data.delivery.remainingSimulatedMinutes} minutos simulados. No es una ETA real.`);
    put('#tracking-explanation', data.status === 'delivered'
      ? 'El mapa conserva la ruta de este pedido. No muestra otros clientes ni el siguiente destino del repartidor.'
      : 'La ruta es un recorrido ficticio dentro del escenario. La disponibilidad y el avance dependen del operador.');
  } else {
    put('#tracking-explanation', data.reason === 'historical' ? 'Este pedido histórico no tiene ruta simulada. Su estado guardado no se modifica.'
      : 'Aún no hay repartidor compatible disponible. Esperando zona, capacidad, reservas y disponibilidad; no hay hora de llegada.');
  }
  if (data.status === 'delivered' || data.reason === 'historical') automatic = false;
  toggle.textContent = automatic ? 'Pausar actualización del mapa' : 'Ver estado actual';
}

async function poll(version) {
  if (version !== generation || !selected) return;
  clearTimeout(timer);
  if (document.hidden) { timer = setTimeout(() => poll(version), 2000); return; }
  try {
    const response = await fetch('/api/tracking', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(15000),
      headers: { 'Content-Type': 'application/json', 'X-Demo-CSRF': csrf },
      body: JSON.stringify({ reference: selected })
    });
    const data = await response.json();
    if (version !== generation) return;
    if (!response.ok) {
      if (![409, 429, 502].includes(response.status)) automatic = false;
      throw new Error(data.error || 'No se pudo consultar el pedido.');
    }
    render(data.tracking);
    message.textContent = 'Datos verificados mediante MCP. Sin llamadas al modelo.';
  } catch (error) {
    if (version !== generation) return;
    // Do not leave another request's coordinates visible after an ownership/error response.
    result.hidden = true; current = null;
    message.textContent = error.name === 'AbortError' || error.name === 'TimeoutError' || error instanceof TypeError
      ? 'No hay conexión reciente. Se ocultó el mapa; puedes volver a consultar.' : error.message;
  } finally {
    if (version === generation) {
      button.disabled = false;
      if (automatic) timer = setTimeout(() => poll(version), 2000);
    }
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  stopReplay(); clearTimeout(timer);
  selected = reference.value.trim(); generation++;
  automatic = true; result.hidden = true; button.disabled = true;
  message.textContent = 'Consultando seguimiento…';
  poll(generation);
});
toggle.addEventListener('click', () => {
  stopReplay(); clearTimeout(timer); generation++;
  automatic = !automatic;
  toggle.textContent = automatic ? 'Pausar actualización del mapa' : 'Ver estado actual';
  if (automatic) poll(generation);
});
replay.addEventListener('click', () => {
  if (!current?.delivery) return;
  stopReplay(); clearTimeout(timer); generation++; automatic = false;
  toggle.textContent = 'Ver estado actual';
  replayLabel.textContent = 'Reproducción visual de la ruta guardada. No cambia la entrega ni el reloj.';
  let frame = 0;
  const route = current.delivery.route;
  replayTimer = setInterval(() => {
    const part = frame / 30, segment = Math.min(route.length - 2, Math.floor(part));
    const ratio = Math.min(1, part - segment), a = route[segment], b = route[segment + 1];
    const [x, y] = project({ latitude: a.latitude + (b.latitude - a.latitude) * ratio,
      longitude: a.longitude + (b.longitude - a.longitude) * ratio });
    marker.setAttribute('cx', x); marker.setAttribute('cy', y);
    frame++;
    if (frame > (route.length - 1) * 30) clearInterval(replayTimer);
  }, 60);
});
window.addEventListener('pagehide', () => { generation++; clearTimeout(timer); stopReplay(); });
window.addEventListener('gas-session-ended', () => {
  generation++; clearTimeout(timer); stopReplay();
  result.hidden = true; current = null; automatic = false;
  reference.disabled = button.disabled = true;
  put('#tracking-customer', '');
  message.textContent = 'La sesión terminó. Vuelve al inicio.';
});

async function start() {
  try {
    const response = await fetch('/api/session', { credentials: 'same-origin', cache: 'no-store' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    if (!data.trackingEnabled) throw new Error('Inicia la web con --tracking después de completar el Workshop 10.');
    csrf = data.csrf;
    put('#tracking-customer', `${data.customer.displayName} · ${data.customer.customerNumber}. Solo tus pedidos.`);
    reference.disabled = button.disabled = false;
    message.textContent = 'Indica un pedido propio. El seguimiento no cambia sus datos.';
    const initial = new URL(location.href).searchParams.get('reference');
    if (/^(ORD|SEG)-DEMO-[0-9]{4}$/.test(initial || '')) { reference.value = initial; form.requestSubmit(); }
  } catch (error) { message.textContent = error.message || 'No se pudo iniciar el seguimiento.'; }
}
start();
