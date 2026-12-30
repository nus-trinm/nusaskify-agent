const $ = s => document.querySelector(s);
const userSelect = $('#user'), notice = $('#notice');
// Display only: the server checks tenant and role again on every request.
const WRITE_ROLES = ['support', 'lead'], APPROVER_ROLE = 'lead';
let me = null;
async function api(path, options={}) {
  const res = await fetch(path, options);
  if (!res.ok) { let err; try { err = await res.json(); } catch { err = {}; } throw new Error(typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail || res.statusText)); }
  return res.status === 204 ? null : res.json();
}
function text(tag, value, cls) { const e = document.createElement(tag); e.textContent = value; if (cls) e.className=cls; return e; }
const canWrite = () => Boolean(me) && WRITE_ROLES.includes(me.role);
const canApprove = () => Boolean(me) && me.role === APPROVER_ROLE;
function showIdentity(user) {
  me = user; userSelect.value = user ? user.username : '';
  $('#identity').textContent = user ? `Tenant: ${user.tenant_id} · Role: ${user.role}` : 'Not logged in';
  $('#logout').hidden = !user; $('#upload-section').hidden = !canWrite(); $('#approvals-section').hidden = !canApprove();
  $('#ask button').disabled = !user; $('#refresh').disabled = !user;
}
async function refresh() {
  notice.textContent=''; $('#documents').replaceChildren(); $('#result').hidden=true;
  if (!me) { $('#documents').append(text('p','Choose a demo user to see documents.','muted')); return; }
  const viewer = me;
  try { const docs = await api('/api/documents'); if (me !== viewer) return; if (!docs.length) $('#documents').append(text('p','No documents uploaded yet.','muted'));
    for (const d of docs) { const row=text('div','','doc'), check=document.createElement('input'), label=document.createElement('label'), del=text('button','×','delete'); check.type='checkbox'; check.value=d.id; label.append(text('span',`${d.title} · v${d.version}`),text('small',`${d.valid_from} — ${d.valid_to}`)); del.title='Delete document'; del.onclick=async()=>{if(confirm(`Delete ${d.title} v${d.version}?`)){try{await api(`/api/documents/${d.id}`,{method:'DELETE'});await refresh()}catch(e){notice.textContent=e.message}}}; label.prepend(check); row.append(label); if (canWrite()) row.append(del); $('#documents').append(row); }
  } catch(e) {notice.textContent=e.message;}
  await refreshApprovals();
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
function renderChunks(container, chunks) { container.replaceChildren(); if(!chunks.length){container.append(text('p','None.','muted'));return} for(const c of chunks){const card=text('div','','chunk');const link=text('a','Open document');link.href=c.link;link.target='_blank';card.append(text('strong',`${c.title} · v${c.version} · chunk ${c.id} · score ${c.score.toFixed(3)}`),text('p',c.content),link);container.append(card)} }
function ticketFields(run) {
  if (!run.proposal) return [];
  const decision = run.approval?.decision, fields = {'Requested by': run.username, Title: run.proposal.title, Priority: run.proposal.priority, Assignee: run.proposal.assignee};
  if (run.ticket_id) fields['Ticket ID'] = run.ticket_id;
  if (decision) fields[decision === 'approved' ? 'Approved by' : 'Rejected by'] = run.approval.decided_by;
  return Object.entries(fields).flatMap(([name, value]) => [text('dt', name), text('dd', value)]);
}
function sources(run) {
  const items = run.documents.map(d => text('p', `${d.title} · v${d.version}`));
  if (run.sources_missing) items.push(text('p', 'Some sources are no longer available.', 'muted'));
  return items.length ? items : [text('p', 'None.', 'muted')];
}
function renderRun(run) {
  $('#run-state').textContent = `Route: ${run.route} · Status: ${run.status}${run.reason ? ` (${run.reason})` : ''}`;
  $('#run-message').textContent = run.message;
  $('#run-masked').hidden = !run.masked?.length;
  $('#run-masked').textContent = run.masked?.length ? `Removed from your request for safety: ${run.masked.join(', ')}.` : '';
  $('#run-notice').hidden = !run.notice; $('#run-notice').textContent = run.notice ?? '';
  $('#search-part').hidden = !run.search_results?.length; renderChunks($('#search-results'), run.search_results ?? []);
  $('#answer-part').hidden = run.answer === undefined;
  $('#answer').textContent = run.answer ?? '';
  renderChunks($('#citations'), run.citations ?? []); renderChunks($('#chunks'), run.chunks ?? []);
  $('#proposal-part').hidden = !run.proposal;
  $('#proposal-title').textContent = run.ticket_id ? 'Ticket' : 'Proposed ticket';
  $('#proposal').replaceChildren(...ticketFields(run));
  $('#run-documents').replaceChildren(...sources(run));
  $('#unverified-part').hidden = !run.agent_message; $('#agent-message').textContent = run.agent_message ?? '';
}
function renderTrace({steps, totals}) {
  $('#trace-steps').replaceChildren(...steps.map(s => {
    const row = document.createElement('tr'), estimate = s.tokens_estimated ? ' (estimated)' : '';
    const tokens = s.input_tokens === null ? '' : `${s.input_tokens} / ${s.output_tokens}${estimate}`;
    row.append(...[s.step, s.type, s.summary, `${s.latency_ms} ms`, tokens, s.error ?? ''].map(value => text('td', value))); return row;
  }));
  const l = totals.latency_ms, cost = totals.cost_usd === null ? 'unknown' : `$${totals.cost_usd.toFixed(6)}`;
  $('#trace-totals').textContent = `Total: ${totals.input_tokens} input and ${totals.output_tokens} output tokens · Cost: ${cost} · Retrieval ${l.retrieval} ms · Model ${l.model} ms · Tool ${l.tool} ms · Waiting for approval ${l.approval} ms`;
}
function renderAudit(records) {
  const describe = value => typeof value === 'object' && value !== null ? Object.entries(value).map(([k, v]) => typeof v === 'object' && v !== null ? describe(v) : `${k}: ${v}`).join(' · ') : String(value);
  $('#audit').hidden = !records.length;
  $('#audit-records').replaceChildren(...records.map(r => {
    const row = document.createElement('tr');
    row.append(...[new Date(r.at).toLocaleString(), r.actor, r.event, describe(r.detail)].map(value => text('td', value))); return row;
  }));
}
async function showRun(run, viewer) {
  const path = `/api/agent/runs/${run.id}`, [trace, records] = await Promise.all([api(`${path}/trace`), api(`${path}/audit`)]);
  // The user may have been switched while the requests were running.
  if (me !== viewer) return;
  renderRun(run); renderTrace(trace); renderAudit(records); $('#result').hidden = false; notice.textContent = '';
}
async function refreshApprovals() {
  $('#approvals').replaceChildren(); if (!canApprove()) return;
  const viewer = me;
  try {
    const [waiting, escalated] = await Promise.all(['waiting_approval', 'escalated'].map(status => api(`/api/agent/runs?status=${status}`)));
    if (me !== viewer) return;
    const cards = [...waiting, ...escalated.filter(run => run.reason === 'ticket_error')].map(approvalCard);
    $('#approvals').replaceChildren(...(cards.length ? cards : [text('p', 'Nothing is waiting.', 'muted')]));
  } catch (err) { if (me === viewer) notice.textContent = err.message; }
}
function approvalCard(run) {
  const card = text('div', '', 'chunk'), fields = document.createElement('dl'), buttons = text('div', '', 'actions');
  const waiting = run.status === 'waiting_approval', approve = text('button', waiting ? 'Approve' : 'Approve again');
  fields.append(...ticketFields(run));
  approve.onclick = () => decide(run, 'approve', buttons); buttons.append(approve);
  if (waiting) { const reject = text('button', 'Reject', 'secondary'); reject.onclick = () => decide(run, 'reject', buttons); buttons.append(reject); }
  else card.append(text('p', run.message));
  card.append(text('p', `Requested ${new Date(run.created_at).toLocaleString()}`, 'muted'), fields, text('h3', 'Documents found during the run'), ...sources(run), buttons);
  return card;
}
async function decide(run, action, buttons) {
  const viewer = me; let failure = '';
  for (const button of buttons.children) button.disabled = true;
  notice.textContent = 'Working…';
  try { await showRun(await api(`/api/agent/runs/${run.id}/${action}`, {method:'POST'}), viewer); }
  catch (err) { failure = err.message; }
  if (me !== viewer) return;
  // Reload the list even after an error: another lead may have decided first.
  await refreshApprovals();
  if (me === viewer && failure) notice.textContent = failure;
}
$('#refresh-approvals').onclick = refreshApprovals;
$('#ask').onsubmit = async e => {
  e.preventDefault();
  const ids = [...document.querySelectorAll('#documents input:checked')].map(x => Number(x.value));
  const asker = me, button = e.target.querySelector('button');
  notice.textContent = 'Working…'; $('#result').hidden = true; button.disabled = true;
  try {
    const run = await api('/api/agent/runs', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:$('#question').value, document_ids:ids.length ? ids : null})});
    await showRun(run, asker);
  } catch (err) { if (me === asker) notice.textContent = err.message; }
  finally { button.disabled = !me; }
};
start();
