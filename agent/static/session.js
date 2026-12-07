// The page receives only session status and CSRF, never OAuth tokens or claims.
window.gasSession = (async () => {
  const response = await fetch('/auth/session', { credentials: 'same-origin', cache: 'no-store' });
  if (response.status === 404) return { loginEnabled: false }; // Earlier local/M2M workshops.
  if (!response.ok) throw new Error('No se pudo verificar la sesión. Recarga la página.');
  const session = await response.json();
  const channel = new BroadcastChannel('gas-login-session');
  channel.onmessage = event => {
    if (event.data === (session.csrf || null)) return;
    session.authenticated = false;
    document.querySelector('#session-name').textContent = 'La sesión cambió. Vuelve al inicio para continuar.';
    document.querySelector('#session-bar').hidden = false;
    document.querySelector('#login').hidden = false;
    document.querySelector('#login').href = '/';
    document.querySelector('#login').textContent = 'Volver al inicio';
    document.querySelector('#logout').hidden = true;
    window.dispatchEvent(new Event('gas-session-ended'));
  };
  channel.postMessage(session.csrf || null);
  const bar = document.querySelector('#session-bar');
  const login = document.querySelector('#login');
  const logout = document.querySelector('#logout');
  bar.hidden = !session.loginEnabled;
  login.hidden = session.authenticated;
  logout.hidden = !session.authenticated;
  document.querySelector('#session-name').textContent = session.authenticated
    ? `Sesión de ${session.customer}` : 'Inicia sesión para consultar y solicitar tus productos.';
  if (new URLSearchParams(location.search).get('login') === 'failed') {
    document.querySelector('#session-name').textContent = 'No se pudo iniciar la sesión o vincular tu cuenta. Inténtalo de nuevo o consulta al operador de la demo.';
    history.replaceState(null, '', '/');
  }
  logout.addEventListener('click', async () => {
    logout.disabled = true;
    try {
      const reply = await fetch('/auth/logout', { method: 'POST', credentials: 'same-origin',
        headers: { 'X-Demo-CSRF': session.csrf }, cache: 'no-store' });
      if (!reply.ok) throw new Error();
      const result = await reply.json();
      channel.postMessage(null);
      window.top.location.href = result.redirect;
    } catch {
      document.querySelector('#session-name').textContent = 'No se pudo cerrar la sesión. Recarga la página.';
      logout.disabled = false;
    }
  });
  return session;
})();
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
window.gasSession.catch(() => {
  document.querySelector('#session-bar').hidden = false;
  document.querySelector('#session-name').textContent = 'No se pudo verificar la sesión. Recarga la página.';
});
