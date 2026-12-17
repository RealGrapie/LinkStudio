"""The phone remote page (one file, no external resources). It reads the token from its own address."""

PAGE = r'''<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="theme-color" content="#1b1c1f">
<title>Link Studio</title>
<style>
:root { --bg:#1b1c1f; --panel:#222327; --surface:#2b2d31; --press:#3e4046; --text:#e4e6e9; --dim:#9b9ea4;
        --faint:#64676d; --accent:#22cf98; --accentSoft:#1f3b33; --danger:#ef4b4b; --amber:#f5a623; }
* { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
html, body { margin:0; background:var(--bg); color:var(--text); font:15px/1.3 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
             -webkit-user-select:none; user-select:none; overscroll-behavior:none; }
main { max-width:480px; margin:0 auto; padding:14px 14px calc(20px + env(safe-area-inset-bottom)); }
header { display:flex; align-items:center; gap:10px; padding:4px 2px 14px; }
.dot { width:10px; height:10px; border-radius:50%; background:var(--faint); flex:none; }
.dot.on { background:var(--accent); }
h1 { font-size:17px; font-weight:600; margin:0; flex:1; }
.rec { color:var(--danger); font-variant-numeric:tabular-nums; font-size:14px; display:none; }
.rec.paused { color:var(--amber); }
section { background:var(--panel); border-radius:14px; padding:14px; margin-bottom:12px; }
h2 { font-size:13px; font-weight:500; color:var(--dim); margin:0 0 10px; }
.modes { display:grid; grid-template-columns:repeat(4,1fr); gap:8px; }
button { font:inherit; color:var(--text); background:var(--surface); border:0; border-radius:10px; padding:0;
         cursor:pointer; touch-action:manipulation; }
button:active { background:var(--press); }
button:disabled { opacity:.4; }
.mode { display:flex; flex-direction:column; align-items:center; gap:6px; padding:12px 2px 10px; font-size:12px; color:var(--dim); }
.mode svg { width:24px; height:24px; stroke:var(--text); }
.mode.on { background:var(--accentSoft); color:var(--accent); }
.mode.on svg { stroke:var(--accent); }
.ptz { display:flex; align-items:center; gap:16px; justify-content:center; }
.stick { position:relative; width:200px; height:200px; border-radius:50%; background:var(--surface); touch-action:none; flex:none; }
.knob { position:absolute; left:50%; top:50%; width:64px; height:64px; margin:-32px 0 0 -32px; border-radius:50%;
        background:var(--press); box-shadow:0 2px 8px #0006; pointer-events:none; }
.arrow { position:absolute; width:0; height:0; border:7px solid transparent; }
.a-up { left:93px; top:14px; border-bottom-color:var(--faint); }
.a-down { left:93px; bottom:14px; border-top-color:var(--faint); }
.a-left { top:93px; left:14px; border-right-color:var(--faint); }
.a-right { top:93px; right:14px; border-left-color:var(--faint); }
.zoom { display:flex; flex-direction:column; align-items:center; gap:8px; }
.zoom button { width:52px; height:52px; font-size:24px; border-radius:26px; }
.zoom span { color:var(--dim); font-size:13px; font-variant-numeric:tabular-nums; }
.row { display:flex; gap:8px; margin-top:12px; }
.row button { flex:1; height:44px; font-size:14px; color:var(--dim); }
.row button.on { background:var(--accentSoft); color:var(--accent); }
.scenes { display:flex; flex-wrap:wrap; gap:8px; }
.scenes button { padding:12px 16px; font-size:14px; }
.empty { color:var(--faint); font-size:14px; }
.recbar { display:flex; gap:10px; }
.recbar button { height:56px; font-size:15px; display:flex; align-items:center; justify-content:center; gap:10px; }
#recBtn { flex:1; }
#recBtn i { width:16px; height:16px; border-radius:50%; background:var(--danger); display:block; }
#recBtn.on i { border-radius:3px; }
#pauseBtn { width:72px; display:none; }
#pauseBtn.on { background:#3b3220; color:var(--amber); }
.pv-head { display:flex; align-items:center; justify-content:space-between; width:100%; background:none;
           padding:0; color:var(--dim); font-size:13px; font-weight:500; }
.pv-head:active { background:none; }
.pv-head svg { width:18px; height:18px; stroke:var(--dim); transition:transform .2s; }
.pv.open .pv-head svg { transform:rotate(180deg); }
.pv-body { display:none; margin-top:10px; border-radius:10px; overflow:hidden; background:#0f1012;
           aspect-ratio:16/9; position:relative; }
.pv.open .pv-body { display:block; }
.pv-body img { width:100%; height:100%; object-fit:contain; display:block; }
.pv-body span { position:absolute; inset:0; display:flex; align-items:center; justify-content:center;
                color:var(--faint); font-size:14px; text-align:center; padding:12px; }
.msg { text-align:center; color:var(--dim); padding:60px 20px; display:none; }
.off main > :not(header):not(.msg) { display:none; }
.off .msg { display:block; }
</style></head>
<body>
<main>
  <header><span class="dot" id="dot"></span><h1>Link Studio</h1><span class="rec" id="rec"></span></header>
  <div class="msg" id="msg"></div>
  <section class="pv" id="pv">
    <button class="pv-head" id="pvHead"><span id="pvTitle"></span>
      <svg viewBox="0 0 24 24" fill="none" stroke-width="2"><path d="M6 9l6 6 6-6"/></svg></button>
    <div class="pv-body"><img id="pvImg" alt=""><span id="pvMsg"></span></div>
  </section>
  <section>
    <div class="modes" id="modes"></div>
  </section>
  <section>
    <div class="ptz">
      <div class="stick" id="stick">
        <span class="arrow a-up"></span><span class="arrow a-down"></span>
        <span class="arrow a-left"></span><span class="arrow a-right"></span>
        <div class="knob" id="knob"></div>
      </div>
      <div class="zoom">
        <button id="zin">+</button><span id="zval">1.0×</span><button id="zout">−</button>
      </div>
    </div>
    <div class="row"><button id="resetBtn"></button><button id="flipBtn"></button></div>
  </section>
  <section>
    <h2 id="scenesTitle"></h2>
    <div class="scenes" id="scenes"></div>
  </section>
  <section class="recbar">
    <button id="recBtn"><i></i><span id="recText"></span></button>
    <button id="pauseBtn"></button>
  </section>
</main>
<script>
const T = new URLSearchParams(location.search).get('t') || '';
const L = {
  ru: { tracking:'Слежение', whiteboard:'Доска', overhead:'Сверху', deskview:'Стол', scenes:'Сцены', noScenes:'Сцен пока нет',
        reset:'Сбросить вид', flip:'Зеркало', record:'Запись', stop:'Остановить', pause:'Пауза', resume:'Дальше',
        preview:'Предпросмотр', previewOff:'Превью закрыто в Link Studio', noCam:'Камера не подключена', lost:'Нет связи с Link Studio…', token:'Отсканируйте QR-код в Link Studio ещё раз' },
  en: { tracking:'Tracking', whiteboard:'Whiteboard', overhead:'Overhead', deskview:'DeskView', scenes:'Scenes', noScenes:'No scenes yet',
        reset:'Reset view', flip:'Mirror', record:'Record', stop:'Stop', pause:'Pause', resume:'Resume',
        preview:'Preview', previewOff:'Preview is closed in Link Studio', noCam:'Camera not connected', lost:'Can\'t reach Link Studio…', token:'Scan the QR code in Link Studio again' } };
const ICONS = {
  tracking:'<svg viewBox="0 0 24 24" fill="none" stroke-width="1.6"><circle cx="12" cy="8" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/></svg>',
  whiteboard:'<svg viewBox="0 0 24 24" fill="none" stroke-width="1.6"><rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M9 20l3-4 3 4"/></svg>',
  overhead:'<svg viewBox="0 0 24 24" fill="none" stroke-width="1.6"><path d="M12 3v12M7 10l5 5 5-5M4 20h16"/></svg>',
  deskview:'<svg viewBox="0 0 24 24" fill="none" stroke-width="1.6"><rect x="4" y="5" width="16" height="10" rx="1.5"/><path d="M2 19h20"/></svg>' };
let S = {}, lang = 'ru', fails = 0;
const $ = id => document.getElementById(id);
const tr = k => (L[lang] || L.en)[k];

function send(cmd, extra) {
  return fetch('/api/cmd?t=' + encodeURIComponent(T), { method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(Object.assign({ cmd }, extra || {})) }).catch(() => {});
}

// preview: folded by default; the stream runs only while it is open, the page is visible and the app's preview is on
let pvOpen = localStorage.getItem('pvOpen') === '1', pvRetry = 0;
function pvUpdate() {
  $('pv').classList.toggle('open', pvOpen);
  $('pvTitle').textContent = tr('preview');
  const img = $('pvImg'), want = pvOpen && S.preview && !document.hidden;
  // S.video is a new number for every stream: after a camera restart the old one would stay frozen
  if (want && (!img.getAttribute('src') || img.dataset.id !== String(S.video))) {
    img.dataset.id = S.video; delete img.dataset.stop;
    img.src = '/api/video?t=' + encodeURIComponent(T) + '&n=' + Date.now();
  }
  if (!want && img.getAttribute('src')) { img.dataset.stop = '1'; img.src = 'data:,'; img.removeAttribute('src'); }
  img.style.visibility = want ? 'visible' : 'hidden';
  $('pvMsg').textContent = want ? '' : (S.connected ? tr('previewOff') : tr('noCam'));
}
$('pvHead').onclick = () => { pvOpen = !pvOpen; localStorage.setItem('pvOpen', pvOpen ? '1' : '0'); pvUpdate(); };
$('pvImg').onerror = () => { const img = $('pvImg'); if (img.dataset.stop) { delete img.dataset.stop; return; } img.removeAttribute('src'); clearTimeout(pvRetry); pvRetry = setTimeout(pvUpdate, 1000); };
document.addEventListener('visibilitychange', pvUpdate);

function render() {
  lang = S.lang === 'en' ? 'en' : 'ru';
  document.documentElement.lang = lang;
  $('dot').className = 'dot' + (S.connected ? ' on' : '');
  const modes = $('modes');
  if (!modes.children.length)
    for (const m of ['tracking', 'whiteboard', 'overhead', 'deskview']) {
      const b = document.createElement('button');
      b.className = 'mode'; b.dataset.m = m;
      b.innerHTML = ICONS[m] + '<span></span>';
      b.onclick = () => send('mode', { name: m });
      modes.appendChild(b);
    }
  for (const b of modes.children) {
    b.classList.toggle('on', S.mode === b.dataset.m);
    b.lastChild.textContent = tr(b.dataset.m);
    b.disabled = !S.connected;
  }
  $('zval').textContent = ((S.zoom || 100) / 100).toFixed(1) + '×';
  $('resetBtn').textContent = tr('reset');
  $('flipBtn').textContent = tr('flip');
  $('flipBtn').classList.toggle('on', !!S.flip);
  $('scenesTitle').textContent = tr('scenes');
  const sc = $('scenes'), names = S.scenes || [];
  if (sc.dataset.k !== JSON.stringify(names)) {
    sc.dataset.k = JSON.stringify(names);
    sc.innerHTML = '';
    names.forEach((n, i) => {
      const b = document.createElement('button');
      b.textContent = n; b.onclick = () => send('scene', { i });
      sc.appendChild(b);
    });
    if (!names.length) sc.innerHTML = '<span class="empty"></span>';
  }
  const e = sc.querySelector('.empty'); if (e) e.textContent = tr('noScenes');
  const recBtn = $('recBtn');
  recBtn.classList.toggle('on', !!S.recording);
  $('recText').textContent = S.recording ? tr('stop') : tr('record');
  recBtn.disabled = !S.connected;
  const p = $('pauseBtn');
  p.style.display = S.recording ? 'block' : 'none';
  p.classList.toggle('on', !!S.paused);
  p.textContent = S.paused ? tr('resume') : tr('pause');
  const rec = $('rec');
  rec.style.display = S.recording ? 'block' : 'none';
  rec.classList.toggle('paused', !!S.paused);
  const s = Math.floor(S.seconds || 0);
  rec.textContent = '● ' + (s >= 3600 ? Math.floor(s / 3600) + ':' : '') +
    String(Math.floor(s / 60) % 60).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  for (const id of ['zin', 'zout', 'resetBtn', 'flipBtn']) $(id).disabled = !S.connected;
  const msg = $('msg');
  document.body.classList.toggle('off', !S.connected);
  msg.textContent = tr('noCam');
  pvUpdate();
}

async function poll() {
  try {
    const r = await fetch('/api/state?t=' + encodeURIComponent(T), { cache:'no-store' });
    if (r.status === 403) { document.body.classList.add('off'); $('msg').textContent = tr('token'); $('dot').className = 'dot'; return setTimeout(poll, 3000); }
    S = await r.json(); fails = 0; render();
  } catch (e) {
    if (++fails > 2) { document.body.classList.add('off'); $('msg').textContent = tr('lost'); $('dot').className = 'dot'; }
  }
  setTimeout(poll, 700);
}

// joystick: drag the knob, the speed grows with the distance (same curve as the desktop stick)
const stick = $('stick'), knob = $('knob');
let jog = null, jogTimer = 0;
function jogSend() { if (jog) send('jog', jog); }
stick.addEventListener('pointerdown', ev => {
  stick.setPointerCapture(ev.pointerId);
  const r = stick.getBoundingClientRect();
  stick._c = { x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width * 0.34 };
  move(ev);
  jogTimer = setInterval(jogSend, 120);
});
function move(ev) {
  const c = stick._c; if (!c) return;
  let dx = ev.clientX - c.x, dy = ev.clientY - c.y;
  const len = Math.hypot(dx, dy);
  if (len > c.r) { dx *= c.r / len; dy *= c.r / len; }
  knob.style.transform = `translate(${dx}px, ${dy}px)`;
  const fx = dx / c.r, fy = dy / c.r;
  jog = { x: Math.sign(fx) * fx * fx, y: Math.sign(fy) * fy * fy };
}
stick.addEventListener('pointermove', move);
function end() {
  if (!stick._c) return;
  stick._c = null; jog = null; clearInterval(jogTimer);
  knob.style.transform = '';
  send('stopJog');
}
stick.addEventListener('pointerup', end);
stick.addEventListener('pointercancel', end);
stick.addEventListener('lostpointercapture', end);

$('zin').onclick = () => send('zoom', { steps: 2 });
$('zout').onclick = () => send('zoom', { steps: -2 });
$('resetBtn').onclick = () => send('reset');
$('flipBtn').onclick = () => send('flip', { on: !S.flip });
$('recBtn').onclick = () => send('record');
$('pauseBtn').onclick = () => send('pause');
render();
poll();
</script>
</body></html>
'''
