(function () {
  'use strict';
  var IS_APP = !!(window.GokuApp || /;\s*wv\)/i.test(navigator.userAgent));
  if (!IS_APP) return;

  var API = (/onrender\.com$|^localhost$|^127\./.test(location.hostname)) ? location.origin : 'https://movx-website-581h.onrender.com';
  var SNOW_KEY = 'gs_xmas_snow_v1';
  var NOTIF_KEY = 'gs_notif_enabled_v1';

  function getPref(k, def) { try { var v = localStorage.getItem(k); return v == null ? def : v === '1'; } catch (e) { return def; } }
  function setPref(k, on) { try { localStorage.setItem(k, on ? '1' : '0'); } catch (e) {} }

  // Inject App-Only Christmas & Settings Styles
  var css = document.createElement('style');
  css.id = 'gs-app-xmas-settings-css';
  css.textContent =
    '.gs-xmas-lights{position:sticky;top:0;z-index:65;display:flex;justify-content:space-around;padding:4px 8px;background:linear-gradient(90deg,rgba(229,9,20,.16),rgba(16,185,129,.16),rgba(245,158,11,.16));border-bottom:1px solid rgba(255,255,255,.1);pointer-events:none}' +
    '.gs-xmas-bulb{width:7px;height:7px;border-radius:50%;animation:gsBulb 1.5s ease-in-out infinite alternate}' +
    '@keyframes gsBulb{0%{opacity:.35;transform:scale(.82)}100%{opacity:1;transform:scale(1.2)}}' +
    '#gsSnowCanvas{position:fixed;inset:0;z-index:55;pointer-events:none}' +
    'html.gs-no-snow #gsSnowCanvas,html.gs-no-snow .gs-xmas-lights{display:none!important}' +
    '.gs-set-ov{position:fixed;inset:0;z-index:210;background:rgba(4,7,14,.68);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);display:flex;align-items:flex-end;opacity:0;transition:opacity .25s}' +
    '.gs-set-ov.in{opacity:1}' +
    '.gs-set-card{width:100%;max-height:88vh;overflow-y:auto;border-radius:28px 28px 0 0;padding:20px 18px calc(22px + env(safe-area-inset-bottom,0px));background:rgba(16,22,38,.94);color:#f8fafc;border-top:1px solid rgba(255,255,255,.2);box-shadow:0 -16px 48px rgba(0,0,0,.55);transform:translateY(100%);transition:transform .3s cubic-bezier(.22,1,.36,1)}' +
    '.gs-set-ov.in .gs-set-card{transform:none}' +
    'html[data-theme=light] .gs-set-card{background:rgba(248,250,252,.97);color:#0f172a;border-top-color:rgba(15,23,42,.12)}' +
    '.gs-set-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}' +
    '.gs-set-head h3{font-size:18px;font-weight:800;display:flex;align-items:center;gap:8px;margin:0}' +
    '.gs-set-x{width:36px;height:36px;border-radius:50%;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.2);color:inherit;display:flex;align-items:center;justify-content:center;cursor:pointer}' +
    'html[data-theme=light] .gs-set-x{background:rgba(15,23,42,.08);border-color:rgba(15,23,42,.12)}' +
    '.gs-set-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border-radius:16px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);margin-bottom:9px}' +
    'html[data-theme=light] .gs-set-row{background:rgba(15,23,42,.04);border-color:rgba(15,23,42,.1)}' +
    '.gs-set-row b{display:block;font-size:13.5px}.gs-set-row small{display:block;font-size:11px;opacity:.7}' +
    '.gs-sw{width:46px;height:26px;border-radius:999px;background:rgba(148,163,184,.35);position:relative;flex:none;cursor:pointer;transition:.2s}' +
    '.gs-sw::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 2px 5px rgba(0,0,0,.35);transition:.2s}' +
    '.gs-sw.on{background:#10b981}.gs-sw.on::after{transform:translateX(20px)}' +
    '.gs-set-actions{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-top:4px}' +
    '.gs-set-act{display:flex;align-items:center;justify-content:center;gap:7px;padding:11px 10px;border-radius:14px;font-size:12.5px;font-weight:700;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);color:inherit;cursor:pointer}' +
    'html[data-theme=light] .gs-set-act{background:rgba(15,23,42,.06);border-color:rgba(15,23,42,.12)}' +
    '.gs-set-promo{width:100%;margin-bottom:9px;background:linear-gradient(135deg,rgba(245,158,11,.24),rgba(239,68,68,.24));border:1px solid rgba(251,191,36,.45);color:#fde68a}' +
    '.gs-set-promo i{color:#fbbf24}' +
    'html[data-theme=light] .gs-set-promo{background:linear-gradient(135deg,#e50914,#f97316);border-color:rgba(229,9,20,.35);color:#ffffff;box-shadow:0 8px 20px rgba(229,9,20,.26)}' +
    'html[data-theme=light] .gs-set-promo i{color:#fef08a}' +
    '.gs-set-share{width:calc(50% - 4.5px);margin:9px auto 0}' +
    '.gs-set-foot{text-align:center;font-size:11px;opacity:.6;margin-top:12px}' +
    '.gs-plans{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}' +
    '.gs-plan{padding:10px 6px;border-radius:14px;text-align:center;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);cursor:pointer;font-size:12px;font-weight:700;color:inherit}' +
    '.gs-plan.on{background:linear-gradient(135deg,#e50914,#ff6a3d);border-color:rgba(255,255,255,.35);color:#fff}' +
    '.gs-fmts{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}' +
    '.gs-fmt{padding:6px 11px;border-radius:999px;font-size:11.5px;font-weight:700;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);color:inherit;cursor:pointer}' +
    '.gs-fmt.on{background:linear-gradient(135deg,#e50914,#ff6a3d);color:#fff;border-color:rgba(255,255,255,.35)}' +
    '.gs-inp{width:100%;padding:11px 13px;border-radius:13px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);color:inherit;font-size:13.5px;margin-bottom:9px;outline:none}' +
    'html[data-theme=light] .gs-inp{background:rgba(15,23,42,.05);border-color:rgba(15,23,42,.14)}';
  document.head.appendChild(css);

  // Christmas Snowfall Canvas
  function initSnow() {
    if (!getPref(SNOW_KEY, true)) document.documentElement.classList.add('gs-no-snow');
    if (!document.getElementById('gsSnowCanvas')) {
      var c = document.createElement('canvas');
      c.id = 'gsSnowCanvas';
      document.body.appendChild(c);
      var ctx = c.getContext('2d');
      var W = 0, H = 0, flakes = [];
      function resize() {
        W = c.width = window.innerWidth;
        H = c.height = window.innerHeight;
        if (!flakes.length) {
          for (var i = 0; i < 36; i++) {
            flakes.push({ x: Math.random() * W, y: Math.random() * H, r: 1.3 + Math.random() * 2.5, s: 0.45 + Math.random() * 0.95, d: Math.random() * Math.PI * 2 });
          }
        }
      }
      resize();
      window.addEventListener('resize', resize);
      (function draw() {
        ctx.clearRect(0, 0, W, H);
        if (!document.documentElement.classList.contains('gs-no-snow')) {
          ctx.fillStyle = 'rgba(255,255,255,0.78)';
          for (var i = 0; i < flakes.length; i++) {
            var f = flakes[i];
            f.y += f.s;
            f.x += Math.sin(f.d += 0.014) * 0.45;
            if (f.y > H + 6) { f.y = -6; f.x = Math.random() * W; }
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
            ctx.fill();
          }
        }
        requestAnimationFrame(draw);
      })();
    }

    // Fairy lights above topbar
    var tb = document.getElementById('topbar');
    if (tb && !document.getElementById('gsXmasLights')) {
      var bar = document.createElement('div');
      bar.id = 'gsXmasLights';
      bar.className = 'gs-xmas-lights';
      var cols = ['#ef4444', '#22c55e', '#fbbf24', '#38bdf8'];
      var h = '';
      for (var j = 0; j < 12; j++) {
        var col = cols[j % cols.length];
        h += '<span class="gs-xmas-bulb" style="background:' + col + ';box-shadow:0 0 8px ' + col + ';animation-delay:' + ((j % 4) * 0.28).toFixed(2) + 's"></span>';
      }
      bar.innerHTML = h;
      tb.parentNode.insertBefore(bar, tb);
    }

    // Festive Santa & Snow icon on Brand
    var bf = document.getElementById('brandFirst');
    if (bf && bf.textContent.indexOf('🎅') === -1) bf.textContent = '🎅 ' + bf.textContent;
  }

  // Open Promotion Booking Sheet
  function openPromoSheet() {
    var ov = document.createElement('div');
    ov.className = 'gs-set-ov';
    var selPlan = '1 Day (₹99)', selFmt = 'Post';
    ov.innerHTML =
      '<div class="gs-set-card" role="dialog" aria-modal="true">' +
        '<div class="gs-set-head"><h3><i class="fa-solid fa-bullhorn" style="color:#fbbf24"></i> Promote With Us</h3><button type="button" class="gs-set-x"><i class="fa-solid fa-xmark"></i></button></div>' +
        '<p style="font-size:12px;opacity:.78;margin-bottom:8px">Reach thousands of daily GokuStark movie users! Choose your plan &amp; format:</p>' +
        '<div class="gs-plans">' +
          '<button type="button" class="gs-plan on" data-p="1 Day (₹99)">1 Day<br/><small>₹99</small></button>' +
          '<button type="button" class="gs-plan" data-p="2 Days (₹179)">2 Days<br/><small>₹179</small></button>' +
          '<button type="button" class="gs-plan" data-p="7 Days (₹499)">7 Days<br/><small>₹499</small></button>' +
        '</div>' +
        '<div style="font-size:11.5px;font-weight:700;opacity:.75;margin-top:6px">Promotion Format:</div>' +
        '<div class="gs-fmts">' +
          '<button type="button" class="gs-fmt on" data-f="Post">📝 Post</button>' +
          '<button type="button" class="gs-fmt" data-f="Image">🖼️ Image</button>' +
          '<button type="button" class="gs-fmt" data-f="Video">🎬 Video</button>' +
          '<button type="button" class="gs-fmt" data-f="Title / Text">🔤 Title / Text</button>' +
          '<button type="button" class="gs-fmt" data-f="Other">➕ Other</button>' +
        '</div>' +
        '<input id="gsPOther" class="gs-inp" style="display:none" placeholder="Describe your custom format..." />' +
        '<input id="gsPTitle" class="gs-inp" placeholder="Brand / Channel / Ad Title *" maxlength="120" />' +
        '<input id="gsPLink" class="gs-inp" placeholder="Link (Telegram / Website / Instagram)" maxlength="250" />' +
        '<input id="gsPContact" class="gs-inp" placeholder="Your Telegram @username or Phone *" maxlength="80" />' +
        '<button type="button" id="gsPSend" class="btn btn-red wide" style="width:100%"><i class="fa-solid fa-paper-plane"></i><span>Book Promotion</span></button>' +
      '</div>';

    function closeP() { ov.classList.remove('in'); document.body.classList.remove('lock'); setTimeout(function () { if (ov.parentNode) ov.parentNode.removeChild(ov); }, 280); }
    ov.querySelector('.gs-set-x').addEventListener('click', closeP);
    ov.addEventListener('click', function (e) { if (e.target === ov) closeP(); });
    ov.querySelectorAll('.gs-plan').forEach(function (b) {
      b.addEventListener('click', function () { ov.querySelectorAll('.gs-plan').forEach(function (x) { x.classList.remove('on'); }); b.classList.add('on'); selPlan = b.dataset.p; });
    });
    ov.querySelectorAll('.gs-fmt').forEach(function (b) {
      b.addEventListener('click', function () {
        ov.querySelectorAll('.gs-fmt').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); selFmt = b.dataset.f;
        ov.querySelector('#gsPOther').style.display = selFmt === 'Other' ? 'block' : 'none';
      });
    });
    ov.querySelector('#gsPSend').addEventListener('click', function () {
      var title = (ov.querySelector('#gsPTitle').value || '').trim();
      var contact = (ov.querySelector('#gsPContact').value || '').trim();
      var link = (ov.querySelector('#gsPLink').value || '').trim();
      var other = (ov.querySelector('#gsPOther').value || '').trim();
      if (!title || !contact) return;
      var btn = ov.querySelector('#gsPSend');
      btn.disabled = true;
      var fmtInfo = selFmt === 'Other' && other ? ('Other: ' + other) : selFmt;
      fetch(API + '/api/request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ type: 'movie', title: '[PROMO ' + selPlan + '] ' + title, details: 'Format: ' + fmtInfo + (link ? ' | Link: ' + link : ''), contact: contact })
      }).then(function () { closeP(); }).catch(function () { btn.disabled = false; });
    });
    document.body.classList.add('lock');
    document.body.appendChild(ov);
    requestAnimationFrame(function () { ov.classList.add('in'); });
  }

  // Open App Settings Sheet
  function openSettings() {
    var notifOn = (window.GokuApp && typeof window.GokuApp.isNotifyEnabled === 'function') ? !!window.GokuApp.isNotifyEnabled() : getPref(NOTIF_KEY, true);
    var isDark = document.documentElement.dataset.theme !== 'light';
    var snowOn = !document.documentElement.classList.contains('gs-no-snow');

    var ov = document.createElement('div');
    ov.className = 'gs-set-ov';
    ov.innerHTML =
      '<div class="gs-set-card" role="dialog" aria-modal="true">' +
        '<div class="gs-set-head"><h3><i class="fa-solid fa-gear" style="color:#ff6a3d"></i> App Settings</h3><button type="button" class="gs-set-x"><i class="fa-solid fa-xmark"></i></button></div>' +
        '<div class="gs-set-row"><div><b>🔔 New Movie Notifications</b><small>Get alerted when new movies are added</small></div><div class="gs-sw ' + (notifOn ? 'on' : '') + '" id="gsSwNotif"></div></div>' +
        '<div class="gs-set-row"><div><b>🌙 Dark Theme</b><small>Switch between Dark &amp; Light look</small></div><div class="gs-sw ' + (isDark ? 'on' : '') + '" id="gsSwTheme"></div></div>' +
        '<div class="gs-set-row"><div><b>❄️ Christmas Snow Effect</b><small>Animated falling snow &amp; festive lights</small></div><div class="gs-sw ' + (snowOn ? 'on' : '') + '" id="gsSwSnow"></div></div>' +
        '<button type="button" class="gs-set-act gs-set-promo" id="gsActPromo"><i class="fa-solid fa-bullhorn"></i> Promote With Us (1d • 2d • 7d Plans)</button>' +
        '<div class="gs-set-actions">' +
          '<button type="button" class="gs-set-act" id="gsActReq"><i class="fa-solid fa-paper-plane" style="color:#ff6a3d"></i> Request / Report</button>' +
          '<button type="button" class="gs-set-act" id="gsActCache"><i class="fa-solid fa-broom" style="color:#10b981"></i> Clear Cache</button>' +
        '</div>' +
        '<button type="button" class="gs-set-act gs-set-share" id="gsActShare"><i class="fa-solid fa-share-nodes" style="color:#38bdf8"></i> Share App</button>' +
        '<div class="gs-set-foot">GokuStark App • 🎄 Merry Christmas Edition</div>' +
      '</div>';

    function closeSettings() { ov.classList.remove('in'); document.body.classList.remove('lock'); setTimeout(function () { if (ov.parentNode) ov.parentNode.removeChild(ov); }, 280); }
    ov.querySelector('.gs-set-x').addEventListener('click', closeSettings);
    ov.addEventListener('click', function (e) { if (e.target === ov) closeSettings(); });

    ov.querySelector('#gsSwNotif').addEventListener('click', function () {
      var on = this.classList.toggle('on');
      setPref(NOTIF_KEY, on);
      if (window.GokuApp && typeof window.GokuApp.setNotifyEnabled === 'function') {
        try { window.GokuApp.setNotifyEnabled(on); } catch (e) {}
      }
    });
    ov.querySelector('#gsSwTheme').addEventListener('click', function () {
      this.classList.toggle('on');
      var tBtn = document.querySelector('[data-act="theme"]');
      if (tBtn) tBtn.click();
    });
    ov.querySelector('#gsSwSnow').addEventListener('click', function () {
      var on = this.classList.toggle('on');
      setPref(SNOW_KEY, on);
      document.documentElement.classList.toggle('gs-no-snow', !on);
    });
    ov.querySelector('#gsActPromo').addEventListener('click', function () { closeSettings(); setTimeout(openPromoSheet, 180); });
    ov.querySelector('#gsActReq').addEventListener('click', function () { closeSettings(); location.hash = '#/request'; });
    ov.querySelector('#gsActCache').addEventListener('click', function () {
      try { localStorage.removeItem('gs_app_movies_v1'); } catch (e) {}
      closeSettings();
      location.reload();
    });
    ov.querySelector('#gsActShare').addEventListener('click', function () {
      var apkUrl = 'https://github.com/goku2203/movx_website/releases/latest/download/GokuStark.apk';
      var shareTitle = 'GokuStark — 4K & HD Movies App';
      var shareText = '🎬 GokuStark — Free 4K & HD Movies App!\n⚡ Fast direct downloads & latest releases.\n📲 Download App: ' + apkUrl;
      if (window.GokuApp && typeof window.GokuApp.shareApp === 'function') {
        try { window.GokuApp.shareApp(shareTitle, shareText); closeSettings(); return; } catch (e) {}
      }
      if (navigator.share) {
        navigator.share({ title: shareTitle, text: '🎬 GokuStark — Free 4K & HD Movies App! ⚡ Fast direct downloads & latest releases.', url: apkUrl }).catch(function () {});
        closeSettings();
        return;
      }
      try {
        var ta = document.createElement('textarea');
        ta.value = shareText;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      } catch (e) {}
      closeSettings();
    });

    document.body.classList.add('lock');
    document.body.appendChild(ov);
    requestAnimationFrame(function () { ov.classList.add('in'); });
  }

  function mountSettingsBtn() {
    var themeBtn = document.querySelector('#topbar [data-act="theme"]');
    if (!themeBtn || document.getElementById('gsSettingsBtn')) return;
    var btn = document.createElement('button');
    btn.id = 'gsSettingsBtn';
    btn.type = 'button';
    btn.className = 'icon-btn';
    btn.setAttribute('aria-label', 'App Settings');
    btn.innerHTML = '<i class="fa-solid fa-gear"></i>';
    btn.addEventListener('click', openSettings);
    themeBtn.parentNode.insertBefore(btn, themeBtn.nextSibling);
  }

  function bootAppSettings() {
    initSnow();
    mountSettingsBtn();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootAppSettings);
  else bootAppSettings();
})();
