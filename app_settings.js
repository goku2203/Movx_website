/* ==========================================================================
 * GokuStark Android App-Only Module (Settings + Christmas Snow UI)
 * Loads ONLY inside the Android App WebView (Mobile & PC browsers untouched!)
 * ========================================================================== */
(function () {
  'use strict';
  var IS_APP = !!(window.GokuApp || /;\s*wv\)/i.test(navigator.userAgent));
  if (!IS_APP) return;

  var KEY_SNOW = 'gs_xmas_snow_v1';
  var KEY_NOTIF = 'gs_app_notif_v1';
  var snowOn = true;
  try { var sv = localStorage.getItem(KEY_SNOW); if (sv !== null) snowOn = sv === '1'; } catch (e) {}

  function getNotifOn() {
    try {
      if (window.GokuApp && typeof window.GokuApp.isNotifyEnabled === 'function') {
        return !!window.GokuApp.isNotifyEnabled();
      }
      var v = localStorage.getItem(KEY_NOTIF);
      return v === null ? true : v === '1';
    } catch (e) { return true; }
  }
  function setNotifOn(val) {
    try { localStorage.setItem(KEY_NOTIF, val ? '1' : '0'); } catch (e) {}
    try {
      if (window.GokuApp && typeof window.GokuApp.setNotifyEnabled === 'function') {
        window.GokuApp.setNotifyEnabled(!!val);
      }
    } catch (e) {}
  }

  // Inject Christmas + Settings CSS
  var css = document.createElement('style');
  css.id = 'gs-app-xmas-settings-css';
  css.textContent =
    '.gs-xmas-lights{position:fixed;top:0;left:0;right:0;z-index:85;height:8px;display:flex;justify-content:space-around;align-items:center;pointer-events:none;padding:0 6px}' +
    '.gs-xmas-lights i{width:6px;height:6px;border-radius:50%;display:block;animation:gsBulb 1.9s ease-in-out infinite}' +
    '.gs-xmas-lights i:nth-child(4n+1){background:#ef4444;box-shadow:0 0 8px #ef4444;animation-delay:0s}' +
    '.gs-xmas-lights i:nth-child(4n+2){background:#10b981;box-shadow:0 0 8px #10b981;animation-delay:.45s}' +
    '.gs-xmas-lights i:nth-child(4n+3){background:#fbbf24;box-shadow:0 0 8px #fbbf24;animation-delay:.9s}' +
    '.gs-xmas-lights i:nth-child(4n+4){background:#38bdf8;box-shadow:0 0 8px #38bdf8;animation-delay:1.35s}' +
    '@keyframes gsBulb{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(.75)}}' +
    '#gsSnowCanvas{position:fixed;inset:0;width:100%;height:100%;z-index:80;pointer-events:none}' +
    'html.gs-xmas-on .brand::before{content:"🎅";font-size:17px;margin-right:5px;filter:drop-shadow(0 2px 6px rgba(229,9,20,.5))}' +
    'html.gs-xmas-on .brand::after{content:"❄️";font-size:12px;margin-left:5px;opacity:.9}' +
    '.gs-set-btn i{color:#cbd5e1;transition:transform .35s ease}' +
    '.gs-set-btn:hover i{transform:rotate(65deg);color:#fff}' +
    '.gs-set-ov{position:fixed;inset:0;z-index:210;background:rgba(4,7,14,.68);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);display:flex;align-items:flex-end;opacity:0;transition:opacity .26s}' +
    '.gs-set-ov.in{opacity:1}' +
    '.gs-set-sheet{width:100%;max-height:85vh;overflow-y:auto;border-radius:28px 28px 0 0;padding:20px 18px calc(22px + env(safe-area-inset-bottom,0px));' +
      'background:linear-gradient(155deg,rgba(22,28,46,.95),rgba(10,14,24,.97));border-top:1px solid rgba(255,255,255,.2);color:#f8fafc;' +
      'box-shadow:0 -18px 48px rgba(0,0,0,.6);transform:translateY(100%);transition:transform .32s cubic-bezier(.22,1,.36,1)}' +
    'html[data-theme=light] .gs-set-sheet{background:linear-gradient(155deg,rgba(255,255,255,.96),rgba(241,245,249,.98));color:#0f172a;border-color:rgba(15,23,42,.12)}' +
    '.gs-set-ov.in .gs-set-sheet{transform:none}' +
    '.gs-set-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}' +
    '.gs-set-head h3{font-size:18px;font-weight:800;display:flex;align-items:center;gap:8px}' +
    '.gs-set-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border-radius:16px;margin-bottom:9px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1)}' +
    'html[data-theme=light] .gs-set-row{background:rgba(15,23,42,.04);border-color:rgba(15,23,42,.08)}' +
    '.gs-set-row b{display:block;font-size:13.5px;font-weight:700}' +
    '.gs-set-row small{display:block;font-size:11px;opacity:.7}' +
    '.gs-sw{width:46px;height:26px;border-radius:99px;background:rgba(148,163,184,.32);position:relative;flex:none;cursor:pointer;transition:background .22s}' +
    '.gs-sw.on{background:linear-gradient(135deg,#10b981,#059669)}' +
    '.gs-sw::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 2px 6px rgba(0,0,0,.35);transition:transform .22s}' +
    '.gs-sw.on::after{transform:translateX(20px)}' +
    '.gs-set-actions{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-top:10px}' +
    '.gs-set-act{display:flex;align-items:center;justify-content:center;gap:7px;padding:11px 10px;border-radius:14px;font-size:12.5px;font-weight:700;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);color:inherit;cursor:pointer}' +
    'html[data-theme=light] .gs-set-act{background:rgba(15,23,42,.06);border-color:rgba(15,23,42,.12)}' +
    '.gs-set-foot{text-align:center;font-size:11px;opacity:.6;margin-top:12px}';
  document.head.appendChild(css);

  // Christmas Snowfall Canvas + Fairy Lights
  var snowCanvas = null, lightsEl = null, flakes = [], animId = null;
  function applyChristmasUi(on) {
    snowOn = !!on;
    try { localStorage.setItem(KEY_SNOW, snowOn ? '1' : '0'); } catch (e) {}
    document.documentElement.classList.toggle('gs-xmas-on', snowOn);
    if (snowOn) {
      if (!lightsEl) {
        lightsEl = document.createElement('div');
        lightsEl.className = 'gs-xmas-lights';
        lightsEl.innerHTML = '<i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i>';
        document.body.appendChild(lightsEl);
      }
      if (!snowCanvas) {
        snowCanvas = document.createElement('canvas');
        snowCanvas.id = 'gsSnowCanvas';
        document.body.appendChild(snowCanvas);
        initSnow();
      }
      lightsEl.style.display = 'flex';
      snowCanvas.style.display = 'block';
    } else {
      if (lightsEl) lightsEl.style.display = 'none';
      if (snowCanvas) snowCanvas.style.display = 'none';
    }
  }

  function initSnow() {
    var ctx = snowCanvas.getContext('2d');
    function resize() {
      snowCanvas.width = window.innerWidth;
      snowCanvas.height = window.innerHeight;
      flakes = [];
      for (var i = 0; i < 36; i++) {
        flakes.push({
          x: Math.random() * snowCanvas.width,
          y: Math.random() * snowCanvas.height,
          r: Math.random() * 2.2 + 0.9,
          vy: Math.random() * 0.9 + 0.4,
          vx: (Math.random() - 0.5) * 0.45,
          a: Math.random() * 0.5 + 0.3
        });
      }
    }
    resize();
    window.addEventListener('resize', resize, { passive: true });
    function tick() {
      if (snowOn && document.visibilityState === 'visible') {
        ctx.clearRect(0, 0, snowCanvas.width, snowCanvas.height);
        for (var i = 0; i < flakes.length; i++) {
          var f = flakes[i];
          f.y += f.vy; f.x += f.vx;
          if (f.y > snowCanvas.height) { f.y = -4; f.x = Math.random() * snowCanvas.width; }
          if (f.x < 0) f.x = snowCanvas.width;
          if (f.x > snowCanvas.width) f.x = 0;
          ctx.beginPath();
          ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
          ctx.fillStyle = 'rgba(255,255,255,' + f.a + ')';
          ctx.fill();
        }
      }
      animId = requestAnimationFrame(tick);
    }
    if (!animId) tick();
  }

  // Open One-Time App Settings Modal
  var ov = null;
  function closeSettings() {
    if (!ov) return;
    var el = ov; ov = null;
    el.classList.remove('in');
    document.body.classList.remove('lock');
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 300);
  }

  function openSettings() {
    if (ov) return;
    var isDark = document.documentElement.dataset.theme !== 'light';
    var notifOn = getNotifOn();
    ov = document.createElement('div');
    ov.className = 'gs-set-ov';
    ov.innerHTML =
      '<div class="gs-set-sheet" role="dialog" aria-modal="true" aria-label="App Settings">' +
        '<div class="gs-set-head">' +
          '<h3><i class="fa-solid fa-gear" style="color:#ff6a3d"></i> App Settings</h3>' +
          '<button type="button" class="icon-btn" id="gsSetClose" aria-label="Close"><i class="fa-solid fa-xmark"></i></button>' +
        '</div>' +
        '<div class="gs-set-row"><div><b>🔔 New Movie Notifications</b><small>Get alerted when new movies are added</small></div><div class="gs-sw ' + (notifOn ? 'on' : '') + '" id="gsSwNotif"></div></div>' +
        '<div class="gs-set-row"><div><b>🌙 Dark Theme</b><small>Switch between Dark &amp; Light look</small></div><div class="gs-sw ' + (isDark ? 'on' : '') + '" id="gsSwTheme"></div></div>' +
        '<div class="gs-set-row"><div><b>❄️ Christmas Snow Effect</b><small>Animated falling snow &amp; festive lights</small></div><div class="gs-sw ' + (snowOn ? 'on' : '') + '" id="gsSwSnow"></div></div>' +
        '<button type="button" class="gs-set-act" id="gsActPromo" style="width:100%;margin-bottom:9px;background:linear-gradient(135deg,rgba(245,158,11,.24),rgba(239,68,68,.24));border-color:rgba(251,191,36,.45);color:#fde68a"><i class="fa-solid fa-bullhorn" style="color:#fbbf24"></i> Promote With Us (1d • 2d • 7d Plans)</button>' +
        '<div class="gs-set-actions">' +
          '<button type="button" class="gs-set-act" id="gsActReq"><i class="fa-solid fa-paper-plane" style="color:#ff6a3d"></i> Request / Report</button>' +
          '<button type="button" class="gs-set-act" id="gsActCache"><i class="fa-solid fa-broom" style="color:#10b981"></i> Clear Cache</button>' +
          '<button type="button" class="gs-set-act" id="gsActShare"><i class="fa-solid fa-share-nodes" style="color:#38bdf8"></i> Share App</button>' +
          '<button type="button" class="gs-set-act" id="gsActReload"><i class="fa-solid fa-rotate" style="color:#fbbf24"></i> Sync Movies</button>' +
        '</div>' +
        '<div class="gs-set-foot">GokuStark App • 🎄 Merry Christmas Edition</div>' +
      '</div>';

    ov.addEventListener('click', function (e) { if (e.target === ov) closeSettings(); });
    ov.querySelector('#gsSetClose').addEventListener('click', closeSettings);
    ov.querySelector('#gsActPromo').addEventListener('click', function () {
      closeSettings();
      location.hash = '#/promotion';
    });
    ov.querySelector('#gsSwNotif').addEventListener('click', function () {
      var next = !this.classList.contains('on');
      this.classList.toggle('on', next);
      setNotifOn(next);
    });
    ov.querySelector('#gsSwTheme').addEventListener('click', function () {
      var tb = document.querySelector('[data-act="theme"]');
      if (tb) tb.click();
      this.classList.toggle('on', document.documentElement.dataset.theme !== 'light');
    });
    ov.querySelector('#gsSwSnow').addEventListener('click', function () {
      var next = !this.classList.contains('on');
      this.classList.toggle('on', next);
      applyChristmasUi(next);
    });
    ov.querySelector('#gsActReq').addEventListener('click', function () {
      closeSettings();
      location.hash = '#/request';
    });
    ov.querySelector('#gsActCache').addEventListener('click', function () {
      try { localStorage.removeItem('gs_app_movies_v1'); } catch (e) {}
      closeSettings();
      location.reload();
    });
    ov.querySelector('#gsActShare').addEventListener('click', function () {
      var url = 'https://github.com/goku2203/movx_website/releases/latest/download/GokuStark.apk';
      if (navigator.share) navigator.share({ title: 'GokuStark Movies App', text: 'Download GokuStark 4K & HD Movies App!', url: url }).catch(function () {});
      else closeSettings();
    });
    ov.querySelector('#gsActReload').addEventListener('click', function () {
      closeSettings();
      location.reload();
    });

    document.body.classList.add('lock');
    document.body.appendChild(ov);
    requestAnimationFrame(function () { requestAnimationFrame(function () { ov.classList.add('in'); }); });
  }

  function mountSettingsBtn() {
    var themeBtn = document.querySelector('#topbar [data-act="theme"]');
    if (!themeBtn || document.getElementById('gsSettingsBtn')) return;
    var btn = document.createElement('button');
    btn.id = 'gsSettingsBtn';
    btn.type = 'button';
    btn.className = 'icon-btn gs-set-btn';
    btn.setAttribute('aria-label', 'App Settings');
    btn.innerHTML = '<i class="fa-solid fa-gear"></i>';
    btn.addEventListener('click', openSettings);
    themeBtn.parentNode.insertBefore(btn, themeBtn.nextSibling);
  }

  function bootAppAddons() {
    mountSettingsBtn();
    applyChristmasUi(snowOn);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootAppAddons);
  else bootAppAddons();
})();
