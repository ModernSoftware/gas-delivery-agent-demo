const opener = document.querySelector('#open-chat');
const closer = document.querySelector('#close-chat');
const panel = document.querySelector('#chat-panel');
const frame = document.querySelector('#chat-frame');

opener.addEventListener('click', async () => {
  try {
    const session = await window.gasSession;
    if (session.loginEnabled && !session.authenticated) {
      location.href = '/auth/login';
      return;
    }
  } catch { return; }
  if (!frame.getAttribute('src'))
    frame.src = frame.dataset.src;

  panel.hidden = false;
  opener.setAttribute('aria-expanded', 'true');
  closer.focus();
});

function closePanel() {
  panel.hidden = true;
  opener.setAttribute('aria-expanded', 'false');
  opener.focus();
}

closer.addEventListener('click', closePanel);
window.addEventListener('gas-session-ended', () => { closePanel(); frame.removeAttribute('src'); });
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !panel.hidden)
    closePanel();
});

// The embedded page can ask its same-origin parent to close on Escape.
window.addEventListener('message', event => {
  if (event.origin === location.origin && event.source === frame.contentWindow && event.data === 'close-gas-chat')
    closePanel();
});
