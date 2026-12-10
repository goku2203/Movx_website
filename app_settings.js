(function () {
  'use strict';
  var IS_APP = !!(window.GokuApp || /;\s*wv\)/i.test(navigator.userAgent));
  if (!IS_APP) return;

  var DEFAULT_API = 'https://movx-website-7fu2.onrender.com';
  var API = (/onrender\.com$|^localhost$|^127\./.test(location.hostname))
    ? location.origin
    : (function () { try { return localStorage.getItem('gs_api_url') || DEFAULT_API; } catch (e) { return DEFAULT_API; } })();

  var SNOW_KEY = 'gs_xmas_snow_v1';
  var NOTIF_KEY = 'gs_notif_enabled_v1';
  var HAPTIC_KEY = 'gs_haptic_sound_v1';
  var BYE_SEEN_KEY = 'gs_xmas_bye_2027_seen';
  var TAP_SOUND_STYLE = 'glass';

  var XMAS_WARN_TS = Date.UTC(2026, 11, 31, 18, 30, 0);
  var XMAS_END_TS  = Date.UTC(2027, 0, 4, 18, 30, 0);
  var NOW_TS = Date.now();
  var IS_XMAS_ACTIVE = NOW_TS < XMAS_END_TS;
  var SHOW_XMAS_BYE  = IS_XMAS_ACTIVE && NOW_TS >= XMAS_WARN_TS;

  var promoPrices = { p1: '₹29', p2: '₹99', p7: '₹299', o1: '₹49', o2: '₹129', o7: '₹349' };
  var payCfg = { upi: '', name: 'Goku Stark' };
  var shareWebsiteUrl = '';
  var audioCtx = null;

  function getPref(k, def) { try { var v = localStorage.getItem(k); return v == null ? def : v === '1'; } catch (e) { return def; } }
  function setPref(k, on) { try { localStorage.setItem(k, on ? '1' : '0'); } catch (e) {} }

  function playTapSound() {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === 'suspended') audioCtx.resume();
      var now = audioCtx.currentTime;
      var osc = audioCtx.createOscillator();
      var gain = audioCtx.createGain();
      if (TAP_SOUND_STYLE === 'glass') {
        osc.type = 'sine';
        osc.frequency.setValueAtTime(1180, now);
        osc.frequency.exponentialRampToValueAtTime(540, now + 0.055);
        gain.gain.setValueAtTime(0.14, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.06);
        osc.connect(gain); gain.connect(audioCtx.destination);
        osc.start(now); osc.stop(now + 0.065);
      } else if (TAP_SOUND_STYLE === 'tap') {
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(440, now);
        osc.frequency.exponentialRampToValueAtTime(120, now + 0.035);
        gain.gain.setValueAtTime(0.16, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.04);
        osc.connect(gain); gain.connect(audioCtx.destination);
        osc.start(now); osc.stop(now + 0.045);
      } else {
        osc.type = 'sine';
        osc.frequency.setValueAtTime(760, now);
        osc.frequency.exponentialRampToValueAtTime(260, now + 0.045);
        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.05);
        osc.connect(gain); gain.connect(audioCtx.destination);
        osc.start(now); osc.stop(now + 0.055);
      }
    } catch (e) {}
  }

  function triggerTapFeedback() {
    var enabled = (window.GokuApp && typeof window.GokuApp.isHapticEnabled === 'function')
      ? !!window.GokuApp.isHapticEnabled()
      : getPref(HAPTIC_KEY, true);
    if (!enabled) return;
    try {
      if (window.GokuApp && typeof window.GokuApp.hapticClick === 'function') {
        window.GokuApp.hapticClick();
        return;
      }
    } catch (e) {}
    playTapSound();
    try { if (navigator.vibrate) navigator.vibrate(25); } catch (e) {}
  }

  document.addEventListener('click', function (e) {
    if (!e || !e.target || typeof e.target.closest !== 'function') return;
    var hit = e.target.closest('#bottomnav button, #topbar [data-act="searchpage"], #topbar .gsd-btn, #topbar #gsSettingsBtn');
    if (hit) triggerTapFeedback();
  }, true);

  function syncRemoteConfig() {
    var apply = function (c) {
      if (!c) return;
      if (typeof c.renderApiUrl === 'string' && /^https?:\/\//i.test(c.renderApiUrl.trim())) {
        API = c.renderApiUrl.trim().replace(/\/+$/, '');
        try { localStorage.setItem('gs_api_url', API); } catch (e) {}
      }
      if (c.promoPrice1Day) promoPrices.p1 = String(c.promoPrice1Day).trim();
      if (c.promoPrice2Days) promoPrices.p2 = String(c.promoPrice2Days).trim();
      if (c.promoPrice7Days) promoPrices.p7 = String(c.promoPrice7Days).trim();
      if (c.promoPrice3Days) promoPrices.p2 = String(c.promoPrice3Days).trim();
      if (c.promoOldPrice1Day) promoPrices.o1 = String(c.promoOldPrice1Day).trim();
      if (c.promoOldPrice3Days || c.promoOldPrice2Days) promoPrices.o2 = String(c.promoOldPrice3Days || c.promoOldPrice2Days).trim();
      if (c.promoOldPrice7Days) promoPrices.o7 = String(c.promoOldPrice7Days).trim();
      if (c.donateUpiId) payCfg.upi = String(c.donateUpiId).trim();
      if (c.donateName) payCfg.name = String(c.donateName).trim();
      if (typeof c.shareWebsiteUrl === 'string' && /^https?:\/\//i.test(c.shareWebsiteUrl.trim())) shareWebsiteUrl = c.shareWebsiteUrl.trim();
    };
    fetch(API + '/api/config', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(apply).catch(function () {
      fetch('site_config.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(apply).catch(function () {});
    });
  }
  syncRemoteConfig();

  function compressImageFile(file, cb) {
    if (!file) return cb('');
    var reader = new FileReader();
    reader.onload = function (ev) {
      var img = new Image();
      img.onload = function () {
        var maxW = 1080, w = img.width, h = img.height;
        if (w > maxW) { h = Math.round(h * (maxW / w)); w = maxW; }
        var cv = document.createElement('canvas');
        cv.width = w; cv.height = h;
        cv.getContext('2d').drawImage(img, 0, 0, w, h);
        try { cb(cv.toDataURL('image/jpeg', 0.78)); } catch (e) { cb(ev.target.result || ''); }
      };
      img.onerror = function () { cb(ev.target.result || ''); };
      img.src = ev.target.result;
    };
    reader.onerror = function () { cb(''); };
    reader.readAsDataURL(file);
  }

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
    '.gs-set-ov.center-pop{align-items:center;justify-content:center;padding:20px}' +
    '.gs-set-card{width:100%;max-height:90vh;overflow-y:auto;border-radius:28px 28px 0 0;padding:20px 18px calc(22px + env(safe-area-inset-bottom,0px));background:rgba(16,22,38,.95);color:#f8fafc;border-top:1px solid rgba(255,255,255,.2);box-shadow:0 -16px 48px rgba(0,0,0,.55);transform:translateY(100%);transition:transform .3s cubic-bezier(.22,1,.36,1)}' +
    '.gs-set-ov.center-pop .gs-set-card{max-width:360px;border-radius:26px;border:1px solid rgba(255,255,255,.22);padding:24px 20px;transform:scale(.94);text-align:center}' +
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
    '.gs-steps{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px}' +
    '.gs-step{padding:8px 6px;border-radius:12px;text-align:center;font-size:11.5px;font-weight:700;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);opacity:.65}' +
    '.gs-step.on{background:linear-gradient(135deg,#e50914,#ff6a3d);border-color:rgba(255,255,255,.35);color:#fff;opacity:1}' +
    '.gs-step.done{background:rgba(16,185,129,.22);border-color:rgba(52,211,153,.45);color:#6ee7b7;opacity:1}' +
    '.gs-promo-info{padding:11px 13px;border-radius:15px;background:rgba(245,158,11,.10);border:1px solid rgba(251,191,36,.28);margin-bottom:11px;font-size:12px;line-height:1.5}' +
    'html[data-theme=light] .gs-promo-info{background:rgba(249,115,22,.08);border-color:rgba(234,88,12,.25)}' +
    '.gs-plans{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0}' +
    '.gs-plan{position:relative;overflow:hidden;padding:12px 6px;border-radius:14px;text-align:center;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);cursor:pointer;font-size:12px;font-weight:700;color:inherit}' +
    '.gs-plan.has-xmas{padding:20px 6px 10px}' +
    '.gs-xmas-tag{position:absolute;top:0;right:0;padding:2px 6px;font-size:8px;font-weight:800;letter-spacing:.02em;color:#fff;background:linear-gradient(135deg,#059669,#16a34a);border-bottom-left-radius:8px;line-height:1.25;white-space:nowrap}' +
    '.gs-old-p{text-decoration:line-through;opacity:.68;font-size:10.5px;font-weight:600;margin-right:4px}' +
    'html[data-theme=light] .gs-plan{background:rgba(15,23,42,.05);border-color:rgba(15,23,42,.12)}' +
    '.gs-plan.on{background:linear-gradient(135deg,#e50914,#ff6a3d);border-color:rgba(255,255,255,.35);color:#fff}' +
    '.gs-fmts{display:flex;flex-wrap:wrap;gap:6px;margin:7px 0 11px}' +
    '.gs-fmt{padding:6px 11px;border-radius:999px;font-size:11.5px;font-weight:700;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);color:inherit;cursor:pointer}' +
    'html[data-theme=light] .gs-fmt{background:rgba(15,23,42,.05);border-color:rgba(15,23,42,.12)}' +
    '.gs-fmt.on{background:linear-gradient(135deg,#e50914,#ff6a3d);color:#fff;border-color:rgba(255,255,255,.35)}' +
    '.gs-inp{width:100%;padding:10px 12px;border-radius:13px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);color:inherit;font-size:13px;margin-bottom:9px;outline:none}' +
    'html[data-theme=light] .gs-inp{background:rgba(15,23,42,.05);border-color:rgba(15,23,42,.14)}' +
    '.gs-sum-box{padding:12px 14px;border-radius:16px;background:rgba(255,255,255,.07);border:1px solid rgba(251,191,36,.38);margin-bottom:11px;font-size:12.5px}' +
    '.gs-pay-box{padding:12px 14px;border-radius:16px;background:rgba(16,185,129,.12);border:1px solid rgba(52,211,153,.35);margin-bottom:11px;text-align:center}' +
    '.gs-proof-box{padding:12px 14px;border-radius:16px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.35);margin-bottom:11px}' +
    '.gs-err{font-size:11.5px;color:#fca5a5;font-weight:700;margin-bottom:8px;text-align:center;display:none}' +
    '@keyframes gsShrink{from{width:100%}to{width:0%}}' +
    '@keyframes gsPop{0%{transform:scale(.5);opacity:0}70%{transform:scale(1.12);opacity:1}100%{transform:scale(1);opacity:1}}' +
    '.gs-shrink-bar{height:8px;border-radius:99px;background:linear-gradient(90deg,#10b981,#fbbf24,#ef4444);animation:gsShrink 3s linear forwards}' +
    'html[data-theme=light] .gs-plan.on,html[data-theme=light] .gs-fmt.on{background:linear-gradient(135deg,#e50914,#ff6a3d)!important;color:#ffffff!important;border-color:rgba(229,9,20,.4)!important}' +
    'html[data-theme=light] .gs-plan.on small{color:#fff!important;opacity:.95}' +
    'html[data-theme=light] .gs-step{background:rgba(15,23,42,.06);border-color:rgba(15,23,42,.12);color:#475569;opacity:1}' +
    'html[data-theme=light] .gs-step.on{background:linear-gradient(135deg,#e50914,#ff6a3d);border-color:rgba(229,9,20,.35);color:#fff}' +
    'html[data-theme=light] .gs-step.done{background:rgba(16,185,129,.16);border-color:rgba(5,150,105,.35);color:#047857}' +
    'html[data-theme=light] .gs-promo-info b{color:#c2410c!important}' +
    'html[data-theme=light] .gs-sum-box{background:rgba(15,23,42,.04);border-color:rgba(234,88,12,.35)}' +
    'html[data-theme=light] .gs-sum-box span{color:#b45309!important}' +
    'html[data-theme=light] #gsSumPrice,html[data-theme=light] #gsPayDone,html[data-theme=light] #gsProofName{color:#047857!important}' +
    'html[data-theme=light] .gs-proof-box{background:rgba(14,165,233,.08);border-color:rgba(2,132,199,.3)}' +
    'html[data-theme=light] .gs-proof-box label{color:#0369a1!important}' +
    'html[data-theme=light] #gsPImgWrap label{color:#b45309!important}' +
    'html[data-theme=light] #gsProofPrev{background:rgba(15,23,42,.08)!important}' +
    'html[data-theme=light] .gs-err{color:#dc2626}' +
    'html[data-theme=light] #gsStepOk div[style*="#fbbf24"]{color:#c2410c!important}';
  document.head.appendChild(css);

  function showXmasFarewellPopup() {
    if (!SHOW_XMAS_BYE) return;
    try { if (localStorage.getItem(BYE_SEEN_KEY) === '1') return; } catch (e) {}
    var ov = document.createElement('div');
    ov.className = 'gs-set-ov center-pop';
    ov.innerHTML =
      '<div class="gs-set-card" role="dialog" aria-modal="true">' +
        '<button type="button" class="gs-set-x" style="position:absolute;top:12px;right:12px" aria-label="Close"><i class="fa-solid fa-xmark"></i></button>' +
        '<div style="width:54px;height:54px;margin:0 auto 12px;border-radius:16px;background:linear-gradient(135deg,#e50914,#10b981);display:flex;align-items:center;justify-content:center;font-size:26px">🎄</div>' +
        '<h3 style="font-size:17px;font-weight:800;margin:0 0 8px">Christmas Edition Ending Soon!</h3>' +
        '<p style="font-size:12.5px;opacity:.82;line-height:1.55;margin:0 0 16px">Thank you for celebrating with <b>GokuStark</b>! Our festive snow &amp; lights theme will automatically switch back to the classic GokuStark look on <b>January 5, 2027</b>.</p>' +
        '<button type="button" class="btn btn-red wide" id="gsXmasByeClose" style="width:100%"><span>Close</span></button>' +
      '</div>';
    function closeBye() {
      try { localStorage.setItem(BYE_SEEN_KEY, '1'); } catch (e) {}
      ov.classList.remove('in');
      setTimeout(function () { if (ov.parentNode) ov.parentNode.removeChild(ov); }, 260);
    }
    ov.querySelector('.gs-set-x').addEventListener('click', closeBye);
    ov.querySelector('#gsXmasByeClose').addEventListener('click', closeBye);
    ov.addEventListener('click', function (e) { if (e.target === ov) closeBye(); });
    document.body.appendChild(ov);
    requestAnimationFrame(function () { ov.classList.add('in'); });
  }

  function initSnow() {
    if (!IS_XMAS_ACTIVE) {
      document.documentElement.classList.add('gs-no-snow');
      var appOrb = document.querySelector('#gsAppLoader .gs-loader-orb');
      if (appOrb && appOrb.querySelector('.fa-snowflake')) {
        appOrb.innerHTML = '<div class="gs-loader-ring"></div>';
      }
      return;
    }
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
        if (document.hidden || document.documentElement.classList.contains('gs-no-snow')) {
          ctx.clearRect(0, 0, W, H);
          setTimeout(function () { requestAnimationFrame(draw); }, 500);
          return;
        }
        ctx.clearRect(0, 0, W, H);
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
        requestAnimationFrame(draw);
      })();
    }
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
    var bf = document.getElementById('brandFirst');
    if (bf && bf.textContent.indexOf('🎅') === -1) bf.textContent = '🎅 ' + bf.textContent;
    setTimeout(showXmasFarewellPopup, 1400);
  }

  function openPromoSheet() {
    var ov = document.createElement('div');
    ov.className = 'gs-set-ov';
    var p1 = promoPrices.p1, p2 = promoPrices.p2, p7 = promoPrices.p7;
    var o1 = IS_XMAS_ACTIVE ? (promoPrices.o1 || '₹49') : '', o2 = IS_XMAS_ACTIVE ? (promoPrices.o2 || '₹129') : '', o7 = IS_XMAS_ACTIVE ? (promoPrices.o7 || '₹349') : '';
    var xTag = IS_XMAS_ACTIVE ? '<span class="gs-xmas-tag">🎄 Xmas Offer</span>' : '', xCls = IS_XMAS_ACTIVE ? ' has-xmas' : '';
    var selPlanName = '1 Day', selPlanPrice = p1, selPlanOld = o1, selFmt = 'Text / Post';
    var payConfirmed = false, proofBase64 = '', adImgBase64 = '', closeInt = null;

    ov.innerHTML =
      '<div class="gs-set-card" role="dialog" aria-modal="true">' +
        '<div class="gs-set-head"><h3><i class="fa-solid fa-bullhorn" style="color:#fbbf24"></i> Promote With Us</h3><button type="button" class="gs-set-x"><i class="fa-solid fa-xmark"></i></button></div>' +
        '<div class="gs-steps" id="gsStepBar"><div class="gs-step on" id="gsInd1">Step 1 • Plan &amp; Details</div><div class="gs-step" id="gsInd2">Step 2 • Pay &amp; Proof</div></div>' +
        '<div id="gsPErr" class="gs-err"></div>' +

        '<div id="gsStep1">' +
          '<div class="gs-promo-info"><b style="color:#fbbf24">🚀 Promote in 2 High-Visibility Spots!</b><br/>Your ad displays on <b>1) Home Screen Spotlight</b> &amp; <b>2) Movie Page (Right Above Download Button)</b> across Android App, Mobile &amp; PC. ' + (IS_XMAS_ACTIVE ? 'Pick a 🎄 Christmas Offer plan' : 'Select your plan &amp; format') + ' &amp; tap <b>Next</b>.</div>' +
          '<div style="font-size:11.5px;font-weight:700;opacity:.8">1. Choose Duration Plan:</div>' +
          '<div class="gs-plans">' +
            '<button type="button" class="gs-plan on' + xCls + '" data-name="1 Day" data-price="' + p1 + '" data-old="' + o1 + '">' + xTag + '1 Day<br/><small>' + (o1 ? '<s class="gs-old-p">' + o1 + '</s>' : '') + '<b>' + p1 + '</b></small></button>' +
            '<button type="button" class="gs-plan' + xCls + '" data-name="3 Days" data-price="' + p2 + '" data-old="' + o2 + '">' + xTag + '3 Days<br/><small>' + (o2 ? '<s class="gs-old-p">' + o2 + '</s>' : '') + '<b>' + p2 + '</b></small></button>' +
            '<button type="button" class="gs-plan' + xCls + '" data-name="7 Days" data-price="' + p7 + '" data-old="' + o7 + '">' + xTag + '7 Days<br/><small>' + (o7 ? '<s class="gs-old-p">' + o7 + '</s>' : '') + '<b>' + p7 + '</b></small></button>' +
          '</div>' +
          '<div style="font-size:11.5px;font-weight:700;opacity:.8;margin-top:4px">2. Choose Promotion Format:</div>' +
          '<div class="gs-fmts">' +
            '<button type="button" class="gs-fmt on" data-f="Text / Post">📝 Text / Post</button>' +
            '<button type="button" class="gs-fmt" data-f="Image">🖼️ Image</button>' +
            '<button type="button" class="gs-fmt" data-f="Video">🎬 Video</button>' +
            '<button type="button" class="gs-fmt" data-f="Other">➕ Other</button>' +
          '</div>' +
          '<input id="gsPTitle" class="gs-inp" placeholder="Brand / Channel / Ad Title *" maxlength="120" />' +
          '<input id="gsPLink" class="gs-inp" placeholder="Target Link (Telegram / Website / Instagram)" maxlength="250" />' +
          '<textarea id="gsPMsg" class="gs-inp" rows="2" placeholder="Ad Text / Short Message *" maxlength="300"></textarea>' +
          '<div id="gsPImgWrap" style="display:none"><label style="font-size:11px;font-weight:700;color:#fbbf24;display:block;margin-bottom:4px">🖼️ Attach Ad Banner Image (Optional):</label><input id="gsPAdImg" type="file" accept="image/*" class="gs-inp" /></div>' +
          '<div id="gsPVidWrap" style="display:none"><input id="gsPVidUrl" class="gs-inp" placeholder="🎬 Video URL or Telegram Video Link *" maxlength="300" /></div>' +
          '<div id="gsPOtherWrap" style="display:none"><input id="gsPOther" class="gs-inp" placeholder="➕ Describe your custom format *" maxlength="120" /></div>' +
          '<input id="gsPContact" class="gs-inp" placeholder="Your Telegram @username or Phone *" maxlength="80" />' +
          '<button type="button" id="gsPNext" class="btn btn-red wide" style="width:100%"><span>Next</span><i class="fa-solid fa-arrow-right"></i></button>' +
        '</div>' +

        '<div id="gsStep2" style="display:none">' +
          '<div class="gs-sum-box">' +
            '<div style="display:flex;justify-content:space-between;align-items:center"><span style="font-size:10.5px;font-weight:800;color:#fbbf24;text-transform:uppercase">Selected Plan</span><b id="gsSumPrice" style="font-size:16px;color:#34d399"></b></div>' +
            '<div id="gsSumPlan" style="font-weight:800;margin-top:3px"></div>' +
            '<div id="gsSumTitle" style="font-size:12px;opacity:.8;margin-top:2px"></div>' +
          '</div>' +
          '<div class="gs-pay-box">' +
            '<div style="font-size:12px;font-weight:700;margin-bottom:8px">Complete payment via UPI (GPay / PhonePe / Paytm)</div>' +
            '<button type="button" id="gsPayNow" class="btn btn-green wide" style="width:100%"><i class="fa-solid fa-indian-rupee-sign"></i><span id="gsPayLbl">Pay Now &amp; Confirm</span></button>' +
            '<div id="gsPayDone" style="display:none;margin-top:8px;font-size:12px;font-weight:700;color:#34d399">✅ Payment Confirmed! Now attach payment screenshot below 👇</div>' +
          '</div>' +
          '<div id="gsProofBox" class="gs-proof-box" style="display:none">' +
            '<label style="font-size:12px;font-weight:700;color:#7dd3fc;display:block;margin-bottom:6px"><i class="fa-solid fa-paperclip"></i> Attach Payment Screenshot *</label>' +
            '<input id="gsProofInput" type="file" accept="image/*" class="gs-inp" style="margin-bottom:6px" />' +
            '<div id="gsProofPrev" style="display:none;align-items:center;gap:8px;padding:6px;border-radius:10px;background:rgba(0,0,0,.35)"><img id="gsProofThumb" style="width:42px;height:42px;border-radius:8px;object-fit:cover" /><span id="gsProofName" style="font-size:11.5px;color:#34d399;font-weight:700"></span></div>' +
          '</div>' +
          '<div style="display:grid;grid-template-columns:1fr 1fr;gap:9px">' +
            '<button type="button" id="gsPBack" class="gs-set-act" style="padding:12px"><i class="fa-solid fa-arrow-left"></i> Back</button>' +
            '<button type="button" id="gsPSend" class="btn btn-red" style="width:100%"><i class="fa-solid fa-paper-plane"></i><span>Submit</span></button>' +
          '</div>' +
        '</div>' +

        '<div id="gsStepOk" style="display:none;text-align:center;padding:18px 6px">' +
          '<div style="width:64px;height:64px;margin:0 auto 12px;border-radius:50%;background:linear-gradient(135deg,#059669,#10b981);display:flex;align-items:center;justify-content:center;color:#fff;font-size:28px;animation:gsPop .45s ease forwards"><i class="fa-solid fa-check"></i></div>' +
          '<h3 style="font-size:18px;font-weight:800;margin:0 0 6px">Promotion Submitted!</h3>' +
          '<p style="font-size:12.5px;opacity:.82;line-height:1.5;margin:0 0 14px">Your ad details &amp; payment screenshot have been sent to Admin on Telegram for verification.</p>' +
          '<div style="font-size:11.5px;font-weight:700;color:#fbbf24;margin-bottom:6px">Returning to Home in <span id="gsSecLeft">3</span>s…</div>' +
          '<div style="width:100%;height:8px;border-radius:99px;background:rgba(255,255,255,.12);overflow:hidden"><div id="gsShrinkBar" class="gs-shrink-bar"></div></div>' +
        '</div>' +
      '</div>';

    function showErr(m) { var e = ov.querySelector('#gsPErr'); e.textContent = m || ''; e.style.display = m ? 'block' : 'none'; }
    function closeP() { clearInterval(closeInt); ov.classList.remove('in'); document.body.classList.remove('lock'); setTimeout(function () { if (ov.parentNode) ov.parentNode.removeChild(ov); }, 280); }
    ov.querySelector('.gs-set-x').addEventListener('click', closeP);
    ov.addEventListener('click', function (e) { if (e.target === ov) closeP(); });

    ov.querySelectorAll('.gs-plan').forEach(function (b) {
      b.addEventListener('click', function () {
        ov.querySelectorAll('.gs-plan').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); selPlanName = b.dataset.name; selPlanPrice = b.dataset.price; selPlanOld = b.dataset.old || '';
      });
    });
    ov.querySelectorAll('.gs-fmt').forEach(function (b) {
      b.addEventListener('click', function () {
        ov.querySelectorAll('.gs-fmt').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); selFmt = b.dataset.f;
        ov.querySelector('#gsPImgWrap').style.display = selFmt === 'Image' ? 'block' : 'none';
        ov.querySelector('#gsPVidWrap').style.display = selFmt === 'Video' ? 'block' : 'none';
        ov.querySelector('#gsPOtherWrap').style.display = selFmt === 'Other' ? 'block' : 'none';
      });
    });
    ov.querySelector('#gsPAdImg').addEventListener('change', function () {
      var f = this.files && this.files[0];
      if (f) compressImageFile(f, function (b64) { adImgBase64 = b64; });
    });
    ov.querySelector('#gsProofInput').addEventListener('change', function () {
      var f = this.files && this.files[0];
      if (!f) return;
      showErr('');
      ov.querySelector('#gsProofName').textContent = f.name;
      compressImageFile(f, function (b64) {
        proofBase64 = b64;
        ov.querySelector('#gsProofThumb').src = b64;
        ov.querySelector('#gsProofPrev').style.display = 'flex';
      });
    });

    ov.querySelector('#gsPNext').addEventListener('click', function () {
      var title = (ov.querySelector('#gsPTitle').value || '').trim();
      var contact = (ov.querySelector('#gsPContact').value || '').trim();
      if (!title || !contact) return showErr('Please enter Ad Title & your Telegram/Phone contact.');
      showErr('');
      ov.querySelector('#gsSumPrice').textContent = selPlanPrice;
      ov.querySelector('#gsSumPlan').textContent = selPlanName + ' • ' + selFmt;
      ov.querySelector('#gsSumTitle').textContent = 'Title: ' + title;
      ov.querySelector('#gsPayLbl').textContent = 'Pay ' + selPlanPrice + ' Now & Confirm';
      ov.querySelector('#gsStep1').style.display = 'none';
      ov.querySelector('#gsStep2').style.display = 'block';
      ov.querySelector('#gsInd1').className = 'gs-step done';
      ov.querySelector('#gsInd2').className = 'gs-step on';
    });

    ov.querySelector('#gsPBack').addEventListener('click', function () {
      showErr('');
      ov.querySelector('#gsStep2').style.display = 'none';
      ov.querySelector('#gsStep1').style.display = 'block';
      ov.querySelector('#gsInd1').className = 'gs-step on';
      ov.querySelector('#gsInd2').className = 'gs-step';
    });

    ov.querySelector('#gsPayNow').addEventListener('click', function () {
      payConfirmed = true;
      showErr('');
      ov.querySelector('#gsPayDone').style.display = 'block';
      ov.querySelector('#gsProofBox').style.display = 'block';
      var amt = (selPlanPrice || '').replace(/[^0-9.]/g, '');
      if (payCfg.upi && payCfg.upi.indexOf('@') > -1) {
        var upiUrl = 'upi://pay?pa=' + encodeURIComponent(payCfg.upi) + '&pn=' + encodeURIComponent(payCfg.name || 'GokuStark') + '&tn=' + encodeURIComponent('Promo ' + selPlanName) + '&cu=INR' + (amt ? '&am=' + amt : '');
        try { window.location.href = upiUrl; } catch (e) {}
      }
    });

    ov.querySelector('#gsPSend').addEventListener('click', function () {
      if (!payConfirmed) return showErr('Please tap Pay Now & Confirm first.');
      if (!proofBase64) return showErr('Please attach your Payment Screenshot.');
      showErr('');
      var btn = ov.querySelector('#gsPSend');
      btn.disabled = true;
      btn.querySelector('span').textContent = 'Sending…';
      var title = (ov.querySelector('#gsPTitle').value || '').trim();
      var contact = (ov.querySelector('#gsPContact').value || '').trim();
      var link = (ov.querySelector('#gsPLink').value || '').trim();
      var msg = (ov.querySelector('#gsPMsg').value || '').trim();
      var vid = (ov.querySelector('#gsPVidUrl').value || '').trim();
      var other = (ov.querySelector('#gsPOther').value || '').trim();
      var fmtInfo = selFmt === 'Other' && other ? ('Other: ' + other) : selFmt;
      var details = 'Format: ' + fmtInfo + (msg ? ' | Text: ' + msg : '') + (link ? ' | Link: ' + link : '') + (vid ? ' | Video: ' + vid : '');

      fetch(API + '/api/request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          type: 'promotion',
          title: '[' + selPlanName + ' • ' + selPlanPrice + '] ' + title,
          details: details,
          contact: contact,
          screenshot: proofBase64,
          ad_image: adImgBase64,
          plan_name: selPlanName,
          plan_price: selPlanPrice,
          plan_old_price: IS_XMAS_ACTIVE ? selPlanOld : '',
          ad_format: fmtInfo,
          ad_title: title,
          ad_text: msg,
          ad_link: link,
          ad_video: vid
        })
      }).then(function () {
        ov.querySelector('#gsStep2').style.display = 'none';
        ov.querySelector('#gsStepBar').style.display = 'none';
        ov.querySelector('#gsStepOk').style.display = 'block';
        var sec = 3;
        closeInt = setInterval(function () {
          sec--;
          if (sec > 0) { var el = ov.querySelector('#gsSecLeft'); if (el) el.textContent = sec; }
          else { clearInterval(closeInt); closeP(); location.hash = '#/'; }
        }, 1000);
      }).catch(function () {
        btn.disabled = false;
        btn.querySelector('span').textContent = 'Submit';
        showErr('Network error. Please try again.');
      });
    });

    document.body.classList.add('lock');
    document.body.appendChild(ov);
    requestAnimationFrame(function () { ov.classList.add('in'); });
  }

  function openSettings() {
    var notifOn = (window.GokuApp && typeof window.GokuApp.isNotifyEnabled === 'function') ? !!window.GokuApp.isNotifyEnabled() : getPref(NOTIF_KEY, true);
    var hapticOn = (window.GokuApp && typeof window.GokuApp.isHapticEnabled === 'function') ? !!window.GokuApp.isHapticEnabled() : getPref(HAPTIC_KEY, true);
    var isDark = document.documentElement.dataset.theme !== 'light';
    var snowOn = !document.documentElement.classList.contains('gs-no-snow');
    var xmasToggleHtml = IS_XMAS_ACTIVE
      ? '<div class="gs-set-row"><div><b>❄️ Christmas Snow Effect</b><small>Animated falling snow &amp; festive lights</small></div><div class="gs-sw ' + (snowOn ? 'on' : '') + '" id="gsSwSnow"></div></div>'
      : '';
    var footTxt = IS_XMAS_ACTIVE ? 'GokuStark App • 🎄 Merry Christmas Edition' : 'GokuStark App • 4K &amp; HD Movies';

    var ov = document.createElement('div');
    ov.className = 'gs-set-ov';
    ov.innerHTML =
      '<div class="gs-set-card" role="dialog" aria-modal="true">' +
        '<div class="gs-set-head"><h3><i class="fa-solid fa-gear" style="color:#ff6a3d"></i> App Settings</h3><button type="button" class="gs-set-x"><i class="fa-solid fa-xmark"></i></button></div>' +
        '<div class="gs-set-row"><div><b>🔔 New Movie Notifications</b><small>Get alerted when new movies are added</small></div><div class="gs-sw ' + (notifOn ? 'on' : '') + '" id="gsSwNotif"></div></div>' +
        '<div class="gs-set-row"><div><b>🔊 Touch Sound &amp; Vibrate</b><small>Click sound &amp; soft vibration on tabs &amp; top icons</small></div><div class="gs-sw ' + (hapticOn ? 'on' : '') + '" id="gsSwHaptic"></div></div>' +
        '<div class="gs-set-row"><div><b>🌙 Dark Theme</b><small>Switch between Dark &amp; Light look</small></div><div class="gs-sw ' + (isDark ? 'on' : '') + '" id="gsSwTheme"></div></div>' +
        xmasToggleHtml +
        '<button type="button" class="gs-set-act gs-set-promo" id="gsActPromo"><i class="fa-solid fa-bullhorn"></i> Promote With Us</button>' +
        '<div class="gs-set-actions">' +
          '<button type="button" class="gs-set-act" id="gsActReq"><i class="fa-solid fa-paper-plane" style="color:#ff6a3d"></i> Request / Report</button>' +
          '<button type="button" class="gs-set-act" id="gsActCache"><i class="fa-solid fa-broom" style="color:#10b981"></i> Clear Cache</button>' +
        '</div>' +
        '<button type="button" class="gs-set-act gs-set-share" id="gsActShare"><i class="fa-solid fa-share-nodes" style="color:#38bdf8"></i> Share App</button>' +
        '<div class="gs-set-foot">' + footTxt + '</div>' +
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
    ov.querySelector('#gsSwHaptic').addEventListener('click', function () {
      var on = this.classList.toggle('on');
      setPref(HAPTIC_KEY, on);
      if (window.GokuApp && typeof window.GokuApp.setHapticEnabled === 'function') {
        try { window.GokuApp.setHapticEnabled(on); } catch (e) {}
      }
      if (on) triggerTapFeedback();
    });
    ov.querySelector('#gsSwTheme').addEventListener('click', function () {
      this.classList.toggle('on');
      var tBtn = document.querySelector('[data-act="theme"]');
      if (tBtn) tBtn.click();
    });
    var swSnow = ov.querySelector('#gsSwSnow');
    if (swSnow) {
      swSnow.addEventListener('click', function () {
        var on = this.classList.toggle('on');
        setPref(SNOW_KEY, on);
        document.documentElement.classList.toggle('gs-no-snow', !on);
      });
    }
    ov.querySelector('#gsActPromo').addEventListener('click', function () { closeSettings(); setTimeout(openPromoSheet, 180); });
    ov.querySelector('#gsActReq').addEventListener('click', function () { closeSettings(); location.hash = '#/request'; });
    ov.querySelector('#gsActCache').addEventListener('click', function () {
      try { localStorage.removeItem('gs_app_movies_v1'); } catch (e) {}
      closeSettings();
      location.reload();
    });
    ov.querySelector('#gsActShare').addEventListener('click', function () {
      var apkUrl = 'https://github.com/goku2203/movx_website/releases/latest/download/GokuStark.apk';
      var webUrl = shareWebsiteUrl || API;
      var shareTitle = 'GokuStark — 4K & HD Movies App';
      var shareText = '🎬 GokuStark — Free 4K & HD Movies App!\n⚡ Fast Telegram downloads & latest releases.\n📲 Download App: ' + apkUrl + '\n🌐 Website: ' + webUrl;
      if (window.GokuApp && typeof window.GokuApp.shareApp === 'function') {
        try { window.GokuApp.shareApp(shareTitle, shareText); closeSettings(); return; } catch (e) {}
      }
      if (navigator.share) {
        navigator.share({ title: shareTitle, text: '🎬 GokuStark — Free 4K & HD Movies App! ⚡ Fast Telegram downloads & latest releases.\n🌐 Website: ' + webUrl, url: apkUrl }).catch(function () {});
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
