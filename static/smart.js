/* The House page's live side: lights and plugs, energy and cameras, through Home Assistant.
   Without a connection it can run on example devices, which live in this page only. */
window.PVSmart = function (o) {
'use strict';
const $ = id => document.getElementById(id), {esc, api, H, box} = o;
const ROOMS = [['living', 'Living room'], ['kitchen', 'Kitchen'], ['entry', 'Entry and porch'], ['office', 'Office'], ['spare', 'Spare room'], ['utility', 'Utility room'], ['garage', 'Garage']];
const ROLES = [['solar', 'Solar', 'power'], ['home', 'House', 'power'], ['grid', 'Grid', 'power'], ['battery', 'Battery power', 'power'], ['battery_level', 'Battery level', 'battery'], ['ev', 'Car charger', 'power']];
const NONE = {connected:false, devices:[], cameras:[], sensors:[], energy:{}, roles:{}, err:'', msg:''};
let d = NONE, demo = false, arrange = false, timer = 0, camT = 0, big = '', last = '', pending = 0;
const live = () => d.connected || demo;
const watts = n => n == null ? '–' : Math.abs(n) >= 1000 ? (Math.abs(n) / 1000).toFixed(2) + ' kW' : Math.round(Math.abs(n)) + ' W';
const example = () => ({...NONE, devices:[['living', 'Living room lamp', 1, 70], ['kitchen', 'Kitchen ceiling', 1, 100], ['entry', 'Porch light', 1, 60], ['office', 'Desk lamp', 0, null], ['spare', 'Spare room light', 0, null], ['garage', 'Garage light', 0, null]].map(([room, name, on, level]) => ({id:'light.example_' + room, kind:'light', name, room, on:!!on, up:true, dim:true, level})),
  cameras:[{id:'example', name:'Driveway', up:true}], energy:{solar:2200, home:960, grid:-310, battery:930, battery_level:64, ev:0}});

/* what the 3D house shows */
function model(){
  const L = {}; if(live()) for(const x of d.devices) if(x.room && x.kind === 'light' && x.on) L[x.room] = Math.max(L[x.room] || 0, x.level == null ? 1 : .25 + .75 * x.level / 100);
  H.lights = live() ? L : {living:1, kitchen:1, entry:1, office:1};
  const e = d.energy; H.show = {solar:'solar' in e, ev:'ev' in e, battery:'battery' in e || 'battery_level' in e};
}
function tags(){
  if(!live() || H.mode === 'walls') return '';
  const e = d.energy, t = (spot, name, v, s) => `<div class="tag" data-spot="${spot}"><span>${name}</span><b>${v}</b>${s ? `<span>${s}</span>` : ''}</div>`;
  if(H.mode === 'outside') return ('solar' in e ? t('solar', 'Solar', watts(e.solar)) : '') + ('home' in e ? t('home', 'House', watts(e.home)) : '')
    + (H.show.battery ? t('battery', 'Battery', e.battery_level != null ? Math.round(e.battery_level) + '%' : watts(e.battery)) : '') + ('ev' in e ? t('ev', 'Car charger', e.ev == null ? '–' : e.ev > 20 ? watts(e.ev) : 'Not charging') : '');
  return ROOMS.map(([id, name]) => { const L = d.devices.filter(x => x.room === id && x.kind === 'light' && x.up); if(!L.length) return ''; const on = L.some(x => x.on);
    return `<button type="button" class="tag rl" data-spot="${id}" data-rl="${id}" aria-pressed="${on}" aria-label="${name} lights"><i></i>${name}</button>`; }).join('');
}
const card = () => { const L = d.devices.filter(x => x.kind === 'light'), n = L.filter(x => x.on).length; return live() ? [n ? n + ' on' : 'All off', L.length + (L.length === 1 ? ' light' : ' lights')] : ['–', 'Not connected yet']; };

/* the panel under the house */
function row(x){
  return `<div class="dev${x.up ? '' : ' off'}"><div><span class="t">${esc(x.name)}</span>${x.up ? '' : '<span class="soft small">Not responding</span>'}</div>`
    + (arrange ? `<select data-room="${esc(x.id)}" aria-label="Room for ${esc(x.name)}"><option value="">No room</option>${ROOMS.map(([k, n]) => `<option value="${k}"${x.room === k ? ' selected' : ''}>${n}</option>`).join('')}</select>`
      : (x.dim && x.on && x.up ? `<input type="range" min="1" max="100" value="${x.level || 100}" data-dim="${esc(x.id)}" aria-label="${esc(x.name)} brightness">` : '') + `<button type="button" class="sw" role="switch" aria-checked="${x.on}" data-dev="${esc(x.id)}" aria-label="${esc(x.name)}"${x.up ? '' : ' disabled'}><i></i></button>`) + '</div>';
}
function flow(){
  const e = d.energy, has = k => k in e, g = e.grid, b = e.battery, R = [];
  if(has('solar')) R.push(['Solar', watts(e.solar), 'making']); if(has('home')) R.push(['House', watts(e.home), 'using']);
  if(has('grid')) R.push(['Grid', watts(g), g == null ? '' : g < -20 ? 'sending out' : g > 20 ? 'buying' : 'idle']);
  if(has('battery') || has('battery_level')) R.push(['Battery', e.battery_level != null ? Math.round(e.battery_level) + '%' : watts(b), b == null ? '' : b > 20 ? 'charging at ' + watts(b) : b < -20 ? 'powering the house at ' + watts(b) : 'idle']);
  if(has('ev')) R.push(['Car charger', watts(e.ev), e.ev > 20 ? 'charging' : 'idle']);
  return R.length ? `<section class="pnl"><div class="top"><h2>Energy now</h2></div>${R.map(r => `<div class="dev"><span class="t">${r[0]}</span><span class="soft small">${r[2]}</span><b>${r[1]}</b></div>`).join('')}</section>` : '';
}
const camSrc = x => demo ? '' : `/api/house/cam?id=${encodeURIComponent(x.id)}&t=${Date.now()}`;
const camPic = x => demo ? '<div class="nocam">Example camera</div>' : `<img alt="${esc(x.name)}" data-pic="${esc(x.id)}" src="${esc(camSrc(x))}">`;
function draw(force){
  if(box.hidden) return; model(); o.onmodel(tags());
  const key = JSON.stringify([d, demo, arrange]), a = document.activeElement; if(!force && key === last) return;
  if(!force && a && box.contains(a) && /^(INPUT|SELECT)$/.test(a.tagName)) return;      // don't pull a slider out from under a finger
  last = key; const keep = a && box.contains(a) && a.dataset.dev;
  if(!live()){ box.innerHTML = `<section class="pnl wide"><div class="top"><h2>Lights, energy and cameras</h2></div><p class="soft">Connect Home Assistant to control your lights from here and see them on the house.</p><div class="row" style="margin-top:12px">${o.admin() ? '<button type="button" class="btn primary" data-tabto="account">Connect</button>' : ''}<button type="button" class="btn" data-demo="1">Try it with example devices</button></div></section>`; return; }
  const by = ROOMS.map(([k, n]) => [n, d.devices.filter(x => x.room === k)]).concat([['No room yet', d.devices.filter(x => !ROOMS.some(r => r[0] === x.room))]]).filter(g => g[1].length);
  box.innerHTML = (demo ? '<p class="soft wide">These are example devices. <button type="button" class="linkish" data-demo="0">Stop the example</button></p>' : '') + (d.err ? `<p class="late wide">${esc(d.msg)}</p>` : '')
    + (d.err ? '' : `<section class="pnl"><div class="top"><h2>Lights and plugs</h2>${demo || !d.devices.length ? '' : `<button type="button" class="linkish" data-arr>${arrange ? 'Done' : 'Choose rooms'}</button>`}</div>${by.map(([n, L]) => `<h3 class="day">${n}</h3>${L.map(row).join('')}`).join('') || '<p class="soft">Home Assistant has no lights or plugs yet.</p>'}</section>`)
    + (d.err ? '' : `<div class="col">${flow()}${d.cameras.length ? `<section class="pnl"><div class="top"><h2>Cameras</h2></div><div class="cams">${d.cameras.map(x => `<button type="button" class="cam" data-cam="${esc(x.id)}">${camPic(x)}<span>${esc(x.name)}</span></button>`).join('')}</div></section>` : ''}</div>`);
  if(keep){ const f = [...box.querySelectorAll('[data-dev]')].find(x => x.dataset.dev === keep); if(f) f.focus({preventScroll:true}); }
}

/* talking to the house */
const seen = () => !document.hidden && o.visible();
function load(){ if(demo || pending) return Promise.resolve(); return api('/api/house').then(r => { if(!pending && !demo){ d = {...NONE, ...r}; draw(); } }, () => { if(d.connected){ d = {...d, err:'network', msg:'Couldn’t update the house. Trying again.'}; draw(); } }); }
function tick(){ clearTimeout(timer); timer = setTimeout(() => { if(!seen()) return; load().then(tick); if(Date.now() - camT > 9000) pics(); }, 5000); }
function pics(){ camT = Date.now(); if(!demo) for(const i of box.querySelectorAll('[data-pic]')) if(i.complete) i.src = camSrc({id:i.dataset.pic}); }
function open(){ draw(true); camT = Date.now(); load().then(tick); }
function set(list, on, level){
  for(const x of list){ x.on = on; if(on && level) x.level = level; if(!on) x.level = null; } draw(true); if(demo) return;
  pending++; Promise.all(list.map(x => api('/api/house/set', {method:'POST', json:{id:x.id, on, ...(level ? {level} : {})}}))).catch(o.fail).then(() => setTimeout(() => { pending--; load(); }, 600));   // lights need a moment to report back
}
const find = id => d.devices.find(x => x.id === id);
box.addEventListener('click', e => { const b = e.target.closest('button'); if(!b) return; const s = b.dataset;
  if(s.dev){ const x = find(s.dev); if(x) set([x], !x.on); }
  else if('arr' in s){ arrange = !arrange; draw(true); }
  else if(s.demo){ demo = s.demo === '1'; d = demo ? example() : NONE; draw(true); if(!demo) load().then(tick); }
  else if(s.cam) show(s.cam); });
box.addEventListener('change', e => { const s = e.target.dataset;
  if(s.dim){ const x = find(s.dim); e.target.blur(); if(x) set([x], true, +e.target.value); }
  if(s.room){ const id = s.room; api('/api/house/place', {method:'POST', json:{id, room:e.target.value}}).then(r => { d = {...NONE, ...r}; draw(true); }, o.fail); } });
function room(id){ const L = d.devices.filter(x => x.room === id && x.kind === 'light' && x.up); if(L.length) set(L, !L.some(x => x.on)); }
/* one camera, larger, with a new picture about every second */
function show(id){
  const x = d.cameras.find(c => c.id === id); if(!x) return; const m = $('camD'); big = id; $('camN').textContent = x.name; $('camP').innerHTML = demo ? '<div class="nocam">Your camera’s picture shows here.</div>' : `<img alt="${esc(x.name)}">`; m.showModal(); if(demo) return;
  const i = $('camP').firstChild; const next = () => { if(big === id && m.open) i.src = camSrc(x); }; i.onload = () => { $('camE').textContent = ''; setTimeout(next, 1000); }; i.onerror = () => { $('camE').textContent = 'No picture right now. Trying again.'; setTimeout(next, 5000); }; next();
}
$('camD').addEventListener('close', () => { big = ''; $('camP').innerHTML = ''; $('camE').textContent = ''; });
$('camD').addEventListener('click', e => { if(e.target === $('camD') || e.target.closest('[data-x]')) $('camD').close(); });
document.addEventListener('visibilitychange', () => { if(seen()) load().then(tick); });

/* Settings. The token goes straight to the server and isn't kept on the page */
const S = $('houseSet');
function drawSet(){
  S.hidden = !o.admin(); const ok = d.connected && !demo;
  S.innerHTML = '<h2>Home Assistant</h2>' + (ok ? `<p class="${d.err ? 'late' : 'soft'}">${d.err ? esc(d.msg) : 'Connected. The Keep can switch lights and plugs and show cameras. It can’t open locks or garage doors.'}</p>` : '<p class="soft">Control lights and see cameras and energy use on the House page.</p>')
    + (!ok || d.err === 'auth' ? '<form id="haForm"><label class="fld">Address<input id="haUrl" inputmode="url" autocomplete="off" placeholder="http://192.168.1.50:8123" required></label><label class="fld">Long-lived access token<input id="haTok" type="password" autocomplete="off" required></label><p class="soft small">In Home Assistant, open your profile, then Security, and create a long-lived access token. It’s saved encrypted on this server.</p><p class="late small" id="haErr" role="alert"></p><button class="btn primary">Connect</button></form>' : '')
    + (ok && !d.err ? `<h3>Energy readings</h3><p class="soft small">Pick the ones you have. Solar panels, a battery or a car charger then appear on the house.</p>${ROLES.map(([k, n, kind]) => `<label class="fld">${n}<select data-role="${k}"><option value="">None</option>${d.sensors.filter(x => x.kind === kind).map(x => `<option value="${esc(x.id)}"${d.roles[k] === x.id ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>`).join('')}` : '')
    + (ok ? '<div class="row" style="margin-top:12px"><button type="button" class="btn danger" data-haoff>Disconnect</button></div>' : '');
}
S.addEventListener('submit', e => { e.preventDefault(); const b = S.querySelector('form button'), json = {url:$('haUrl').value, token:$('haTok').value}; b.disabled = true; $('haErr').textContent = '';
  api('/api/house/connect', {method:'POST', json}).then(r => { demo = false; d = {...NONE, ...r}; drawSet(); o.toast('Home Assistant connected'); }, x => { b.disabled = false; $('haTok').value = ''; $('haErr').textContent = x.message; }); });
S.addEventListener('change', e => { const r = e.target.dataset.role; if(r) api('/api/house/role', {method:'POST', json:{role:r, id:e.target.value}}).then(x => { d = {...NONE, ...x}; drawSet(); }, x => { o.fail(x); drawSet(); }); });
S.addEventListener('click', e => { if(e.target.closest('[data-haoff]') && confirm('Disconnect Home Assistant? Nothing changes in Home Assistant.')) api('/api/house/disconnect', {method:'POST', json:{}}).then(() => { d = NONE; drawSet(); }, o.fail); });
function settings(){ drawSet(); if(o.admin()) api('/api/house').then(r => { if(demo) demo = false; d = {...NONE, ...r}; if(!$('haUrl') || !$('haUrl').value && !$('haTok').value) drawSet(); }, o.fail); }
return {open, draw, room, card, settings, model, tags};
};
