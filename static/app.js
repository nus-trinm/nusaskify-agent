const $ = s => document.querySelector(s);
const userSelect = $('#user'), notice = $('#notice');
// Display only: the server checks tenant and role again on every request.
const WRITE_ROLES = ['support', 'lead'];
let me = null;
async function api(path, options={}) {
  const res = await fetch(path, options);
  if (!res.ok) { let err; try { err = await res.json(); } catch { err = {}; } throw new Error(typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail || res.statusText)); }
  return res.status === 204 ? null : res.json();
}
function text(tag, value, cls) { const e = document.createElement(tag); e.textContent = value; if (cls) e.className=cls; return e; }
const canWrite = () => Boolean(me) && WRITE_ROLES.includes(me.role);
function showIdentity(user) {
  me = user; userSelect.value = user ? user.username : '';
  $('#identity').textContent = user ? `Tenant: ${user.tenant_id} · Role: ${user.role}` : 'Not logged in';
  $('#logout').hidden = !user; $('#upload-section').hidden = !canWrite();
  $('#ask button').disabled = !user; $('#refresh').disabled = !user;
}
async function refresh() {
  notice.textContent=''; $('#documents').replaceChildren(); $('#result').hidden=true;
  if (!me) { $('#documents').append(text('p','Choose a demo user to see documents.','muted')); return; }
  const viewer = me;
  try { const docs = await api('/api/documents'); if (me !== viewer) return; if (!docs.length) $('#documents').append(text('p','No documents uploaded yet.','muted'));
    for (const d of docs) { const row=text('div','','doc'), check=document.createElement('input'), label=document.createElement('label'), del=text('button','×','delete'); check.type='checkbox'; check.value=d.id; label.append(text('span',`${d.title} · v${d.version}`),text('small',`${d.valid_from} — ${d.valid_to}`)); del.title='Delete document'; del.onclick=async()=>{if(confirm(`Delete ${d.title} v${d.version}?`)){try{await api(`/api/documents/${d.id}`,{method:'DELETE'});await refresh()}catch(e){notice.textContent=e.message}}}; label.prepend(check); row.append(label); if (canWrite()) row.append(del); $('#documents').append(row); }
  } catch(e) {notice.textContent=e.message;}
}
async function login(username) {
  try { showIdentity(await api('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username})})); await refresh(); }
  catch(e) { showIdentity(me); notice.textContent=e.message; }
}
async function logout() {
  try { await api('/api/logout',{method:'POST'}); showIdentity(null); await refresh(); }
  catch(e) { showIdentity(me); notice.textContent=e.message; }
}
async function start() {
  // Restore an existing session after a page reload; 401 just means nobody is logged in.
  let user = null; try { user = await api('/api/me'); } catch {}
  showIdentity(user); await refresh();
}
userSelect.onchange=()=>userSelect.value ? login(userSelect.value) : logout(); $('#logout').onclick=logout; $('#refresh').onclick=refresh;
$('#upload').onsubmit=async e=>{e.preventDefault();notice.textContent='Indexing document…';const button=e.target.querySelector('button');button.disabled=true;try{await api('/api/documents',{method:'POST',body:new FormData(e.target)});e.target.reset();await refresh();notice.textContent='Document indexed.'}catch(err){notice.textContent=err.message}finally{button.disabled=false}};
function renderChunks(container, chunks) { container.replaceChildren(); if(!chunks.length){container.append(text('p','None.','muted'));return} for(const c of chunks){const card=text('div','','chunk');card.append(text('strong',`${c.title} · v${c.version} · chunk ${c.id} · score ${c.score.toFixed(3)}`),text('p',c.content));container.append(card)} }
$('#ask').onsubmit=async e=>{e.preventDefault();const ids=[...document.querySelectorAll('#documents input:checked')].map(x=>Number(x.value));if(!ids.length){notice.textContent='Select at least one document.';return} notice.textContent='Searching…';const asker=me,button=e.target.querySelector('button');button.disabled=true;try{const data=await api('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:$('#question').value,document_ids:ids})});if(me!==asker)return;$('#answer').textContent=data.answer;renderChunks($('#citations'),data.citations);renderChunks($('#chunks'),data.chunks);$('#result').hidden=false;notice.textContent=''}catch(err){if(me===asker)notice.textContent=err.message}finally{button.disabled=!me}};
start();
