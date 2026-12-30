// Shows the text of one document. The API checks the session and the tenant; this page holds no data.
const $ = s => document.querySelector(s);
async function api(path) {
  const res = await fetch(path);
  if (res.status === 401) throw new Error('Choose a demo user on the start page first.');
  if (!res.ok) throw new Error(res.status === 404 ? 'Document not found.' : 'The document could not be loaded.');
  return res.json();
}
function mark() {
  document.querySelectorAll('#text .marked').forEach(e => e.classList.remove('marked'));
  const passage = document.getElementById(location.hash.slice(1));
  if (passage?.classList.contains('passage')) { passage.classList.add('marked'); passage.scrollIntoView({block: 'center'}); }
}
async function show() {
  const id = Number(location.pathname.split('/').pop());
  try {
    const [chunks, documents] = await Promise.all([api(`/api/documents/${id}/chunks`), api('/api/documents')]);
    const about = documents.find(d => d.id === id);
    if (about) { $('#title').textContent = `${about.title} · v${about.version}`; $('#validity').textContent = `Valid from ${about.valid_from} to ${about.valid_to}`; }
    // Links point to passages of one strategy; show the passages of that one, in order.
    const target = chunks.find(c => `#chunk-${c.id}` === location.hash), strategy = target?.strategy ?? 'semantic';
    $('#text').replaceChildren(...chunks.filter(c => c.strategy === strategy).map(c => {
      const p = document.createElement('p'); p.id = `chunk-${c.id}`; p.className = 'passage'; p.textContent = c.content; return p;
    }));
    mark();
  } catch (err) { $('#notice').textContent = err.message; }
}
addEventListener('hashchange', mark);
show();
