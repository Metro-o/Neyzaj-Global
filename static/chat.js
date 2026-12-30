(function () {
  var toggle = document.getElementById('chatToggle');
  var panel = document.getElementById('chatPanel');
  var closeBtn = document.getElementById('chatClose');
  var iconOpen = document.getElementById('chatToggleIconOpen');
  var iconClose = document.getElementById('chatToggleIconClose');
  var messagesEl = document.getElementById('chatMessages');
  var form = document.getElementById('chatForm');
  var input = document.getElementById('chatInput');
  if (!toggle || !panel || !form || !input || !messagesEl) return;

  var history = [];
  var rendered = false;
  var sending = false;

  var esc = function (s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  var appendBubble = function (role, text) {
    var row = document.createElement('div');
    row.className = role === 'user' ? 'flex justify-end' : 'flex justify-start';
    var bubble = document.createElement('div');
    bubble.className = role === 'user'
      ? 'max-w-[85%] rounded-2xl rounded-br-sm bg-ink text-paper px-3.5 py-2.5 leading-relaxed'
      : 'max-w-[85%] rounded-2xl rounded-bl-sm bg-paper border border-mist text-ink px-3.5 py-2.5 leading-relaxed';
    bubble.innerHTML = esc(text).replace(/\n/g, '<br>');
    row.appendChild(bubble);
    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  };

  var typingRow = null;
  var showTyping = function () {
    typingRow = document.createElement('div');
    typingRow.className = 'flex justify-start';
    typingRow.innerHTML = '<div class="rounded-2xl rounded-bl-sm bg-paper border border-mist text-ink/50 px-3.5 py-2.5 text-xs">Typing...</div>';
    messagesEl.appendChild(typingRow);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  };
  var hideTyping = function () {
    if (typingRow && typingRow.parentNode) typingRow.parentNode.removeChild(typingRow);
    typingRow = null;
  };

  var renderHistory = function () {
    if (rendered) return;
    rendered = true;
    if (!history.length) {
      appendBubble('assistant', "Hi! I'm the NEYZAJ support assistant. Ask me about orders, payments, downloads, or selling on NEYZAJ.");
      return;
    }
    history.forEach(function (turn) {
      appendBubble(turn.role, turn.content);
    });
  };

  var setOpen = function (open) {
    panel.classList.toggle('hidden', !open);
    toggle.setAttribute('aria-expanded', String(open));
    iconOpen.classList.toggle('hidden', open);
    iconClose.classList.toggle('hidden', !open);
    if (open) {
      renderHistory();
      input.focus();
    }
  };

  toggle.addEventListener('click', function () {
    setOpen(panel.classList.contains('hidden'));
  });
  if (closeBtn) closeBtn.addEventListener('click', function () { setOpen(false); });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (sending) return;
    var message = input.value.trim();
    if (!message) return;

    appendBubble('user', message);
    history.push({ role: 'user', content: message });
    input.value = '';
    sending = true;
    showTyping();

    fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: message, history: history.slice(-10) })
    })
      .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
      .then(function (result) {
        hideTyping();
        var reply = (result.ok && result.data && result.data.reply) || "Sorry, something went wrong. Please try again or use the Contact page.";
        appendBubble('assistant', reply);
        history.push({ role: 'assistant', content: reply });
      })
      .catch(function () {
        hideTyping();
        appendBubble('assistant', "Sorry, I couldn't reach the server. Please check your connection and try again.");
      })
      .then(function () {
        sending = false;
      });
  });
})();
