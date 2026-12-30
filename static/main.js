(function () {
  var t = function (k, f) { return window.NEYZAJ_T ? window.NEYZAJ_T(k, f) : f; };
  var esc = function (s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  // Mobile menu
  var menuBtn = document.getElementById('menuBtn');
  var mobileNav = document.getElementById('mobileNav');
  if (menuBtn && mobileNav) {
    var setMenu = function (open) {
      mobileNav.classList.toggle('hidden', !open);
      menuBtn.setAttribute('aria-expanded', String(open));
    };

    menuBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      var open = mobileNav.classList.contains('hidden');
      setMenu(open);
    });

    mobileNav.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        setMenu(false);
      });
    });

    document.addEventListener('click', function (e) {
      if (!mobileNav.contains(e.target) && !menuBtn.contains(e.target)) {
        setMenu(false);
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        setMenu(false);
      }
    });
  }

  // Newsletter signup
  var form = document.getElementById('newsletterForm');
  var msg = document.getElementById('newsletterMsg');
  if (form && msg) {
    var btn = form.querySelector('button[type="submit"]');
    var show = function (key, fallback, ok) {
      msg.textContent = t(key, fallback);
      msg.className = 'mt-3 text-sm font-medium min-h-[1.25rem] ' + (ok ? 'text-[#0A5F67]' : 'text-[#B3361A]');
    };
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var email = form.elements.email.value.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        show('news.invalid', 'Enter a valid email address.', false);
        return;
      }
      btn.disabled = true;
      fetch(form.action, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email })
      }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok && d.ok }; }); })
        .then(function (res) {
          if (res.ok) { form.reset(); show('news.ok', "Thanks! You're subscribed.", true); }
          else { show('news.invalid', 'Enter a valid email address.', false); }
        })
        .catch(function () { show('news.fail', 'Something went wrong. Try again.', false); })
        .finally(function () { btn.disabled = false; });
    });
  }
})();


// Toast notifications (flash messages)
(function () {
  var stack = document.getElementById('toastStack');
  if (!stack) return;

  var dismiss = function (el) {
    el.style.transition = 'opacity 0.25s ease, transform 0.25s ease';
    el.style.opacity = '0';
    el.style.transform = 'translateY(-8px)';
    setTimeout(function () { el.remove(); }, 250);
  };

  Array.prototype.slice.call(stack.querySelectorAll('.toast')).forEach(function (t) {
    var closeBtn = t.querySelector('.toast-close');
    if (closeBtn) closeBtn.addEventListener('click', function () { dismiss(t); });
    setTimeout(function () { dismiss(t); }, 5000);
  });
})();


// Back to top button
(function () {
  var btn = document.getElementById('backToTop');
  if (!btn) return;

  var toggle = function () {
    btn.classList.toggle('is-visible', window.scrollY > 400);
  };

  window.addEventListener('scroll', toggle, { passive: true });
  toggle();

  btn.addEventListener('click', function () {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
})();


// Optimistic cart updates (Add to cart / Remove from cart)
(function () {
  var badge = document.getElementById('cartBadge');
  var cartLink = document.getElementById('cartLink');
  var forms = document.querySelectorAll('.js-cart-form');
  if (!badge || !cartLink || !forms.length) return;

  var getCount = function () {
    return parseInt(badge.textContent, 10) || 0;
  };

  var setCount = function (n) {
    n = Math.max(0, n);
    badge.textContent = n > 99 ? '99+' : String(n);
    badge.classList.toggle('hidden', n === 0);
    cartLink.setAttribute('aria-label', 'Cart' + (n ? ', ' + n + ' item' + (n !== 1 ? 's' : '') : ''));
  };

  var showErrorToast = function (message) {
    var stack = document.getElementById('toastStack');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'toastStack';
      stack.className = 'fixed top-20 right-4 sm:right-6 z-50 flex flex-col gap-2.5 w-[calc(100%-2rem)] max-w-sm';
      stack.setAttribute('aria-live', 'polite');
      document.body.appendChild(stack);
    }

    var el = document.createElement('div');
    el.className = 'toast flex items-start gap-3 rounded-xl border border-coral/30 bg-white shadow-card px-4 py-3 text-sm';
    el.setAttribute('role', 'status');
    el.innerHTML =
      '<span class="shrink-0 mt-0.5 grid place-items-center w-6 h-6 rounded-full bg-coral/15 text-coral">' +
      '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 8v5M12 16.5h.01"/></svg>' +
      '</span>' +
      '<span class="flex-1 font-semibold text-ink pt-0.5"></span>' +
      '<button type="button" class="toast-close shrink-0 text-ink/40 hover:text-ink transition-colors" aria-label="Dismiss notification">' +
      '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>' +
      '</button>';
    el.querySelector('span.flex-1').textContent = message;

    var dismiss = function () {
      el.style.transition = 'opacity 0.25s ease, transform 0.25s ease';
      el.style.opacity = '0';
      el.style.transform = 'translateY(-8px)';
      setTimeout(function () { el.remove(); }, 250);
    };
    el.querySelector('.toast-close').addEventListener('click', dismiss);
    stack.appendChild(el);
    setTimeout(dismiss, 5000);
  };

  Array.prototype.forEach.call(forms, function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();

      var action = form.dataset.action;
      var qtyInput = form.querySelector('[name="quantity"]');
      var qty = qtyInput ? (parseInt(qtyInput.value, 10) || 1) : 1;
      var previousCount = getCount();
      var row = form.dataset.rowTarget ? document.getElementById(form.dataset.rowTarget) : null;

      if (action === 'add') {
        setCount(previousCount + qty);
      } else if (action === 'remove' && row) {
        setCount(previousCount - 1);
        row.style.transition = 'opacity 0.2s ease';
        row.style.opacity = '0';
      }

      fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { 'X-Requested-With': 'fetch' }
      })
        .then(function (r) {
          if (!r.ok) throw new Error('request failed');
          return r.json();
        })
        .then(function (data) {
          setCount(data.cart_count);
          if (action === 'remove' && row) {
            setTimeout(function () {
              row.remove();
              if (!document.querySelector('[data-cart-row]')) window.location.reload();
            }, 200);
          }
        })
        .catch(function () {
          setCount(previousCount);
          if (row) { row.style.opacity = '1'; }
          showErrorToast(action === 'remove' ? "Couldn't remove that item. Please try again." : "Couldn't add that to your cart. Please try again.");
        });
    });
  });
})();


// Warn users already on the site when an admin turns on maintenance mode
(function () {
  var POLL_MS = 15000;
  var RELOAD_AFTER_MS = 6000;
  var warned = false;

  var showMaintenanceToast = function () {
    if (warned) return;
    warned = true;

    var stack = document.getElementById('toastStack');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'toastStack';
      stack.className = 'fixed top-20 right-4 sm:right-6 z-50 flex flex-col gap-2.5 w-[calc(100%-2rem)] max-w-sm';
      stack.setAttribute('aria-live', 'assertive');
      document.body.appendChild(stack);
    }

    var el = document.createElement('div');
    el.className = 'toast flex items-start gap-3 rounded-xl border border-coral/30 bg-white shadow-card px-4 py-3 text-sm';
    el.setAttribute('role', 'alert');
    el.innerHTML =
      '<span class="shrink-0 mt-0.5 grid place-items-center w-6 h-6 rounded-full bg-coral/15 text-coral">' +
      '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 8v5M12 16.5h.01"/></svg>' +
      '</span>' +
      '<span class="flex-1 font-semibold text-ink pt-0.5"></span>';
    var tFn = window.NEYZAJ_T || function (k, f) { return f; };
    el.querySelector('span.flex-1').textContent = tFn('maint.alert', "NEYZAJ GLOBAL is going into maintenance. This page will refresh shortly.");
    stack.appendChild(el);

    setTimeout(function () { window.location.reload(); }, RELOAD_AFTER_MS);
  };

  var poll = function () {
    fetch('/api/status', { headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data && data.maintenance) showMaintenanceToast();
      })
      .catch(function () {});
  };

  setInterval(poll, POLL_MS);
})();


// Fade the trust cards up one after another when they scroll into view
(function () {
  var wrap = document.getElementById('trustCards');
  if (!wrap || !('IntersectionObserver' in window)) return;
  var cards = Array.prototype.slice.call(wrap.querySelectorAll('.trust-card'));
  document.documentElement.classList.add('js-reveal');
  var io = new IntersectionObserver(function (entries) {
    if (!entries[0].isIntersecting) return;
    io.disconnect();
    cards.forEach(function (c, i) { setTimeout(function () { c.classList.add('is-visible'); }, i * 90); });
  }, { threshold: 0.15 });
  io.observe(wrap);
})();