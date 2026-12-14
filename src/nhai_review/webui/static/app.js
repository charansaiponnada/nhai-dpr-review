// Local review UI: package files | source document | suggestions.
// Reads /api/run, shows each file with its evidence highlighted (/api/doc, /api/page, /api/source)
// and saves officer decisions (/api/review). No external calls.

const FAMILY_LABELS = {
  crossdoc: 'Cross-document', schedule: 'Technical schedules', estimate: 'Cost estimate',
  workbook: 'Workbook integrity', package: 'Completeness', extraction: 'Extraction',
};
const BUCKET_ORDER = ['critical', 'major', 'minor', 'advisory', 'manual', 'alert'];
const BUCKET_LABELS = {
  critical: 'Critical', major: 'Major', minor: 'Minor', advisory: 'Advisory',
  manual: 'Manual check', alert: 'Could not check',
};
const REVIEW_LABELS = { draft: 'Open', accepted: 'Accepted', rejected: 'Rejected', needs_info: 'Needs info' };
const PACKAGE = '__package__';
const ZOOMS = [0.5, 0.67, 0.8, 1, 1.25, 1.5, 2];

const state = {
  data: null, evidence: new Map(), rules: new Map(), reviews: {}, files: [],
  byDoc: new Map(), evFindings: new Map(), docCache: new Map(),
  file: '', doc: null, selectedId: null, status: 'all', bucket: '', zoom: 3, filtered: [],
};

const $ = id => document.getElementById(id);

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function family(f) {
  const rule = state.rules.get(f.rule_id);
  return rule ? rule.family : (f.rule_id.startsWith('EXT') ? 'extraction' : 'other');
}
// One bucket per finding: the severity of a FAIL, else its verdict.
function bucket(f) {
  if (f.verdict === 'FAIL') return f.severity || 'minor';
  return f.verdict === 'MANUAL_CHECK' ? 'manual' : 'alert';
}
const rank = b => BUCKET_ORDER.indexOf(b);
function worst(findings) {
  return findings.map(bucket).sort((a, b) => rank(a) - rank(b))[0];
}
function reviewOf(f) { return (state.reviews[f.id] || {}).status || 'draft'; }
function evOf(ref) { return state.evidence.get(ref.evidence_id); }
function docKey(ev) { return ev.locator.kind === 'package' ? PACKAGE : ev.locator.document; }
function docsOf(f) {
  const out = [];
  for (const r of f.evidence || []) {
    const e = evOf(r);
    if (e && !out.includes(docKey(e))) out.push(docKey(e));
  }
  return out;
}
function locText(loc) {
  if (!loc) return '';
  if (loc.kind === 'pdf') return `${loc.document} · p${loc.page}`;
  if (loc.kind === 'xlsx') return `${loc.document} · [${loc.sheet}] ${loc.cell || ''}`;
  if (loc.kind === 'pptx') return `${loc.document} · slide ${loc.slide}`;
  if (loc.kind === 'package') return 'Package file list';
  return loc.document || loc.kind || '';
}
function shortLoc(loc) {
  if (loc.kind === 'pdf') return `p${loc.page}`;
  if (loc.kind === 'xlsx') return `[${loc.sheet}] ${loc.cell || ''}`;
  return locText(loc);
}
function fileIcon(name) {
  if (name === '') return '<span class="ficon all">ALL</span>';
  if (name === PACKAGE) return '<span class="ficon pkg">PKG</span>';
  const ext = name.split('.').pop().toLowerCase();
  if (ext === 'pdf') return '<span class="ficon pdf">PDF</span>';
  if (ext.startsWith('xls')) return '<span class="ficon xls">XLS</span>';
  if (ext === 'kmz' || ext === 'kml') return '<span class="ficon kmz">KMZ</span>';
  return `<span class="ficon oth">${esc(ext.slice(0, 3).toUpperCase())}</span>`;
}
const base = p => p.split('/').pop();

// ---------------------------------------------------------------------------------------------

function buildIndex() {
  for (const f of state.data.findings) {
    for (const d of docsOf(f)) {
      if (!state.byDoc.has(d)) state.byDoc.set(d, []);
      state.byDoc.get(d).push(f);
    }
    for (const r of f.evidence || []) {
      if (!state.evFindings.has(r.evidence_id)) state.evFindings.set(r.evidence_id, []);
      state.evFindings.get(r.evidence_id).push(f);
    }
  }
}

function renderTop() {
  const m = state.data.manifest || {};
  const when = m.generated_at ? new Date(m.generated_at).toLocaleString() : '';
  $('crumb').textContent = `${m.package || 'Package'} · ${(m.files || []).length} files read · run ${when}`;
  const total = state.data.findings.length;
  const done = state.data.findings.filter(f => reviewOf(f) !== 'draft').length;
  $('progress').innerHTML = `<span>${done} of ${total} reviewed</span><span class="bar"><i style="width:${total ? done / total * 100 : 0}%"></i></span>`;
  const passed = (state.data.rule_summaries || []).reduce((a, r) => a + r.passed, 0);
  $('stRun').textContent = `${total} observations · ${passed.toLocaleString()} checks passed · ${state.rules.size} rules`;
}

function renderModelMenu() {
  const packs = state.rules.size;
  $('modelMenu').innerHTML = `
    <div class="menu-label">Decides verdicts</div>
    <div class="menu-item active">
      <span class="mi-icon">⚙</span>
      <div><div class="mi-name">Rules engine <span class="pill on">Active</span></div>
      <div class="mi-desc">${packs} rule packs. Deterministic: the same package always gives the same findings, each with evidence.</div></div>
      <span>✓</span>
    </div>
    <div class="menu-sep"></div>
    <div class="menu-label">Assists (optional)</div>
    <div class="menu-item disabled">
      <span class="mi-icon">✦</span>
      <div><div class="mi-name">Local LLM <span class="pill">Not configured</span></div>
      <div class="mi-desc">An OpenAI-compatible model on this machine (for example llama.cpp or Ollama). It may extract text and word suggestions, never set a verdict or severity.</div></div>
    </div>
    <div class="menu-sep"></div>
    <div class="menu-foot">Runs locally. No document leaves this machine.</div>`;
}

function renderTree() {
  const names = new Set(state.files);
  const known = new Set(state.files.map(base));
  for (const d of state.byDoc.keys()) if (d !== PACKAGE && !known.has(d)) names.add(d);
  for (const f of (state.data.manifest || {}).files || []) if (!known.has(f.name)) names.add(f.name);

  const item = (key, label, cls = '') => {
    const fs = key === '' ? state.data.findings : (state.byDoc.get(key) || []);
    const badge = fs.length ? `<span class="badge b-${worst(fs)}">${fs.length}</span>` : '';
    return `<button class="file ${cls} ${state.file === key ? 'on' : ''} ${state.doc === key && key ? 'open' : ''}" data-file="${esc(key)}" title="${esc(label)}">
      ${fileIcon(key === '' || key === PACKAGE ? key : label)}<span class="name">${esc(label)}</span>${badge}</button>`;
  };
  let html = item('', 'All observations');
  if (state.byDoc.has(PACKAGE)) html += item(PACKAGE, 'Package checks');
  html += '<div class="tree-sep"></div>';
  const folders = new Map();
  for (const p of [...names].sort((a, b) => a.localeCompare(b))) {
    const i = p.lastIndexOf('/');
    const dir = i < 0 ? '' : p.slice(0, i);
    if (!folders.has(dir)) folders.set(dir, []);
    folders.get(dir).push(p);
  }
  for (const [dir, paths] of [...folders].sort((a, b) => a[0].localeCompare(b[0]))) {
    if (dir) html += `<div class="folder">▾ ${esc(dir)}</div>`;
    html += paths.map(p => item(base(p), base(p), dir ? 'indent' : '')).join('');
  }
  $('tree').innerHTML = html;
  $('fileCount').textContent = `${names.size}`;
}

function matches(f) {
  if (state.file && !docsOf(f).includes(state.file)) return false;
  if (state.bucket && bucket(f) !== state.bucket) return false;
  const rv = reviewOf(f);
  if (state.status === 'open' && rv !== 'draft') return false;
  if (state.status === 'reviewed' && rv === 'draft') return false;
  const q = $('searchInput').value.trim().toLowerCase();
  if (!q) return true;
  const ev = (f.evidence || []).map(r => { const e = evOf(r); return e ? `${locText(e.locator)} ${e.text}` : ''; }).join(' ');
  return [f.rule_id, f.title, f.detail, f.suggested_action, ev].join(' ').toLowerCase().includes(q);
}

function compare(a, b) {
  return rank(bucket(a)) - rank(bucket(b)) || a.rule_id.localeCompare(b.rule_id) || a.id.localeCompare(b.id);
}

function renderChips() {
  const scope = state.data.findings.filter(f => !state.file || docsOf(f).includes(state.file));
  const counts = Object.fromEntries(BUCKET_ORDER.map(b => [b, 0]));
  for (const f of scope) counts[bucket(f)] += 1;
  $('sevChips').innerHTML = BUCKET_ORDER.filter(b => counts[b]).map(b =>
    `<button class="chip b-${b} ${state.bucket === b ? 'on' : ''}" data-bucket="${b}"><i class="dot b-${b}"></i>${BUCKET_LABELS[b]} <b>${counts[b]}</b></button>`).join('');
}

function cardHtml(f) {
  const b = bucket(f), rv = reviewOf(f), active = f.id === state.selectedId;
  const first = (f.evidence || []).map(evOf).find(Boolean);
  const status = rv !== 'draft' ? `<span class="status ${rv}">${REVIEW_LABELS[rv]}</span>` : '';
  let body = '';
  if (active) {
    const rule = state.rules.get(f.rule_id) || {};
    const review = state.reviews[f.id] || { status: 'draft', note: '' };
    const chips = (f.evidence || []).map(r => {
      const e = evOf(r);
      if (!e) return `<span class="ev-chip">missing ${esc(r.evidence_id)}</span>`;
      return `<button class="ev-chip" data-ev="${esc(e.id)}" title="${esc(locText(e.locator))}: ${esc(e.text)}">
        <span class="r">${esc(String(r.role || '').replace(/_/g, ' '))}</span><span>${esc(shortLoc(e.locator))}</span><span class="v">${esc(e.text)}</span></button>`;
    }).join('');
    body = `<div class="sug-body">
      ${f.detail ? `<p class="sug-detail">${esc(f.detail)}</p>` : ''}
      <div class="ev-chips">${chips}</div>
      ${f.suggested_action ? `<div class="change"><div class="change-h">✎ Suggested change</div><p>${esc(f.suggested_action)}</p></div>` : ''}
      ${rule.title ? `<details class="why"><summary>Why: ${esc(rule.title)} · threshold source ${esc(rule.source || '')}</summary><p>${esc(rule.interpretation || '')}</p></details>` : ''}
      <div class="actions">
        <button class="act accepted ${review.status === 'accepted' ? 'on' : ''}" data-act="accepted">✓ Accept</button>
        <button class="act rejected ${review.status === 'rejected' ? 'on' : ''}" data-act="rejected">✕ Reject</button>
        <button class="act needs_info ${review.status === 'needs_info' ? 'on' : ''}" data-act="needs_info">? Needs info</button>
      </div>
      <textarea class="note" id="note" placeholder="Note for the record (optional)">${esc(review.note || '')}</textarea>
      <div class="saved"><span id="savedMsg"></span><span>Machine-generated · ${review.status === 'draft' ? 'draft' : 'reviewed'}</span></div>
    </div>`;
  }
  return `<article class="sug b-${b} ${active ? 'active' : ''}" data-id="${esc(f.id)}">
    <div class="sug-top"><span class="rule">${esc(f.rule_id)}</span><span class="sev">${BUCKET_LABELS[b]}</span>
      <span>· ${esc(FAMILY_LABELS[family(f)] || '')}</span><span class="grow"></span>${status}</div>
    <div class="sug-title">${esc(f.title)}</div>
    ${first && !active ? `<div class="sug-loc">${esc(locText(first.locator))}</div>` : ''}
    ${body}
  </article>`;
}

function renderList() {
  state.filtered = state.data.findings.filter(matches).sort(compare);
  $('sugCount').textContent = state.filtered.length;
  renderChips();
  if (!state.filtered.length) {
    $('sugList').innerHTML = `<p class="empty">${state.file && !(state.byDoc.get(state.file) || []).length ? 'No observations point to this file.' : 'No suggestions match these filters.'}</p>`;
    $('sugPos').textContent = '';
    return;
  }
  $('sugList').innerHTML = state.filtered.map(cardHtml).join('');
  const i = state.filtered.findIndex(f => f.id === state.selectedId);
  $('sugPos').textContent = i < 0 ? `${state.filtered.length} open` : `${i + 1} of ${state.filtered.length}`;
  const card = $('sugList').querySelector('.sug.active');
  if (card) card.scrollIntoView({ block: 'nearest' });
}

// Select a finding: show it in the list and its evidence in the document pane.
function select(id, opts = {}) {
  const f = state.data.findings.find(x => x.id === id);
  if (!f) return;
  state.selectedId = id;
  history.replaceState(null, '', `#${id}`);
  renderList();
  const docs = docsOf(f);
  const target = opts.doc || (docs.includes(state.doc) ? state.doc : (state.file && docs.includes(state.file) ? state.file : docs[0]));
  openDoc(target || null, opts.ev);
}

function selectFirst() {
  if (!state.filtered.some(f => f.id === state.selectedId)) {
    if (state.filtered.length) select(state.filtered[0].id);
    else { state.selectedId = null; renderList(); openDoc(state.file || null); }
  } else renderList();
}

function step(delta) {
  if (!state.filtered.length) return;
  const i = state.filtered.findIndex(f => f.id === state.selectedId);
  const next = state.filtered[Math.max(0, Math.min(state.filtered.length - 1, i + delta))];
  if (next) select(next.id);
}

// ---------------------------------------------------------------------------------------------
// Document pane

function emptyDoc(big, small) {
  $('docBody').dataset.doc = '';
  $('docBody').innerHTML = `<div class="doc-empty"><div><div class="big">${esc(big)}</div>${esc(small || '')}</div></div>`;
}

function setDocHead(name, info) {
  $('docTitle').innerHTML = name ? `${fileIcon(name === PACKAGE ? PACKAGE : name)}<span class="name">${esc(name === PACKAGE ? 'Package file list' : name)}</span>` : '';
  const pdf = info && info.kind === 'pdf';
  $('pager').hidden = !pdf;
  $('docTools').querySelector('.zoom').hidden = !pdf;
  $('pageTotal').textContent = pdf ? info.pages.length : '';
  const n = name ? (state.byDoc.get(name) || []).length : 0;
  $('docInfo').textContent = name ? `${n} observation${n === 1 ? '' : 's'}` : '';
  $('stDoc').textContent = name && name !== PACKAGE ? name : '';
}

async function loadDoc(name) {
  if (state.docCache.has(name)) return state.docCache.get(name);
  const res = await fetch(`/api/doc?name=${encodeURIComponent(name)}`, { cache: 'no-store' });
  const info = await res.json();
  if (!res.ok) throw new Error(info.error || 'could not open file');
  state.docCache.set(name, info);
  return info;
}

async function openDoc(name, evId) {
  state.doc = name;
  renderTree();
  setDocHead(name, state.docCache.get(name));
  if (!name) { emptyDoc('Select a file or a suggestion', 'Evidence is highlighted in the source document.'); return; }
  if (name === PACKAGE) { renderPackageDoc(); return; }
  if (!state.data.sources_available) {
    emptyDoc('Source files are not attached', 'Start the UI with: nhai-review serve --out <run> --package <folder>');
    return;
  }
  let info;
  try {
    if (!state.docCache.has(name)) $('docBody').innerHTML = '<div class="doc-empty">Opening…</div>';
    info = await loadDoc(name);
  } catch (err) {
    emptyDoc(`Could not open ${name}`, err.message);
    return;
  }
  if (state.doc !== name) return;
  setDocHead(name, info);
  if (info.kind === 'pdf') renderPdf(name, info, evId);
  else if (info.kind === 'xlsx') renderSheets(name, info);
  else emptyDoc(name, 'No viewer for this file type yet.');
}

function renderPdf(name, info, evId) {
  const body = $('docBody');
  if (body.dataset.doc !== name) {
    body.dataset.doc = name;
    const byPage = new Map();
    for (const m of info.marks) {
      if (!state.evFindings.has(m.evidence_id)) continue;
      if (!byPage.has(m.page)) byPage.set(m.page, []);
      byPage.get(m.page).push(m);
    }
    const src = n => `/api/page?name=${encodeURIComponent(name)}&page=${n}`;
    body.innerHTML = `<div class="pages" style="--zoom:${ZOOMS[state.zoom]}">${info.pages.map(([w, h], i) => {
      const n = i + 1;
      const marks = (byPage.get(n) || []).map(m => {
        const [x0, y0, x1, y1] = m.bbox;
        const pad = 2;
        return `<div class="mark" data-ev="${esc(m.evidence_id)}" style="left:${(x0 - pad) / w * 100}%;top:${(y0 - pad) / h * 100}%;width:${(x1 - x0 + 2 * pad) / w * 100}%;height:${(y1 - y0 + 2 * pad) / h * 100}%"><span class="tag"></span></div>`;
      }).join('');
      return `<div class="page" data-page="${n}" style="aspect-ratio:${w} / ${h}"><span class="pno">Page ${n}</span>
        <img loading="lazy" src="${src(n)}" alt="${esc(name)} page ${n}">${marks}</div>`;
    }).join('')}</div>`;
    body.querySelectorAll('.mark').forEach(el => el.addEventListener('click', () => {
      const fs = state.evFindings.get(el.dataset.ev) || [];
      const i = fs.findIndex(f => f.id === state.selectedId);
      const next = fs[(i + 1) % fs.length];
      if (next) {
        if (!state.filtered.some(f => f.id === next.id)) resetFilters(false);
        select(next.id, { doc: name, ev: el.dataset.ev });
      }
    }));
  }
  paintMarks();
  const sel = evId ? body.querySelector(`.mark[data-ev="${CSS.escape(evId)}"]`) : body.querySelector('.mark.on');
  if (sel) {
    sel.scrollIntoView({ block: 'center', behavior: 'smooth' });
    sel.classList.remove('flash'); void sel.offsetWidth; sel.classList.add('flash');
  }
  updatePageNow();
}

function paintMarks() {
  $('docBody').querySelectorAll('.mark').forEach(el => {
    const fs = state.evFindings.get(el.dataset.ev) || [];
    const b = worst(fs);
    el.className = `mark b-${b}${fs.some(f => f.id === state.selectedId) ? ' on' : ''}`;
    el.title = fs.map(f => `${f.rule_id}: ${f.title}`).join('\n');
    el.querySelector('.tag').textContent = fs.map(f => f.rule_id).filter((v, i, a) => a.indexOf(v) === i).join(' · ');
  });
}

function updatePageNow() {
  const body = $('docBody');
  const pages = [...body.querySelectorAll('.page')];
  if (!pages.length) return;
  const top = body.getBoundingClientRect().top + body.clientHeight / 3;
  let now = 1;
  for (const p of pages) if (p.getBoundingClientRect().top <= top) now = Number(p.dataset.page);
  $('pageNow').textContent = now;
}

function goPage(delta) {
  const n = Number($('pageNow').textContent) + delta;
  const page = $('docBody').querySelector(`.page[data-page="${n}"]`);
  if (page) page.scrollIntoView({ block: 'start', behavior: 'smooth' });
}

function setZoom(delta) {
  state.zoom = Math.max(0, Math.min(ZOOMS.length - 1, state.zoom + delta));
  $('zoomLbl').textContent = `${Math.round(ZOOMS[state.zoom] * 100)}%`;
  const pages = $('docBody').querySelector('.pages');
  if (pages) pages.style.setProperty('--zoom', ZOOMS[state.zoom]);
}

async function renderSheets(name, info) {
  const body = $('docBody');
  const f = state.data.findings.find(x => x.id === state.selectedId);
  const mine = f ? (f.evidence || []).map(r => ({ ref: r, ev: evOf(r) })).filter(x => x.ev && x.ev.locator.document === name && x.ev.locator.kind === 'xlsx') : [];
  body.dataset.doc = `${name}#${state.selectedId}`;
  const key = body.dataset.doc;
  if (!mine.length) {
    const rows = (state.byDoc.get(name) || []).slice().sort(compare);
    body.innerHTML = `<div class="sheet-wrap"><div class="cell-list">${rows.map(x => {
      const e = (x.evidence || []).map(evOf).find(e => e && e.locator.document === name);
      return `<button data-id="${esc(x.id)}"><i class="dot b-${bucket(x)}"></i><span class="rule">${esc(x.rule_id)}</span><span>${esc(x.title)}</span><span class="grow"></span><span class="muted">${esc(e ? shortLoc(e.locator) : '')}</span></button>`;
    }).join('') || '<p class="empty">No observations in this workbook.</p>'}</div></div>`;
    body.querySelectorAll('.cell-list button').forEach(b => b.addEventListener('click', () => select(b.dataset.id, { doc: name })));
    return;
  }
  // One window per sheet, centred on the first cited cell; every cited cell in it is outlined.
  const sheets = [];
  for (const x of mine) if (!sheets.some(s => s.sheet === x.ev.locator.sheet)) sheets.push({ sheet: x.ev.locator.sheet, first: x.ev });
  body.innerHTML = '<div class="sheet-wrap"><div class="doc-empty">Reading workbook…</div></div>';
  const cards = [];
  for (const s of sheets) {
    try {
      const res = await fetch(`/api/source?id=${encodeURIComponent(s.first.id)}`, { cache: 'no-store' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'failed');
      const cited = new Map(mine.filter(x => x.ev.locator.sheet === s.sheet).map(x => [x.ev.locator.cell, x.ref.role]));
      const b = bucket(f);
      const grid = `<table class="grid"><thead><tr><th></th>${data.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
        <tbody>${data.rows.map(([r, vals]) => `<tr><th>${r}</th>${vals.map((v, i) => {
          const cell = `${data.columns[i]}${r}`;
          const on = cited.has(cell);
          return `<td class="${on ? `ev b-${b}` : ''} ${cell === s.first.locator.cell ? 'focus' : ''}" ${on ? `title="${esc(cited.get(cell))}"` : ''}>${esc(v)}</td>`;
        }).join('')}</tr>`).join('')}</tbody></table>`;
      const roles = [...cited].map(([c, role]) => `<span class="role-chip">${esc(String(role || '').replace(/_/g, ' '))} ${esc(c)}</span>`).join('');
      const tabs = info.sheets.map(n => `<span class="${n === s.sheet ? 'on' : ''}">${esc(n)}</span>`).join('');
      cards.push(`<div class="sheet-card"><div class="sc-head">${esc(s.sheet)}<div class="sc-roles">${roles}</div></div>
        <div class="grid-wrap">${grid}</div><div class="sheet-tabs">${tabs}</div></div>`);
    } catch (err) {
      cards.push(`<div class="sheet-card"><div class="sc-head">${esc(s.sheet)}</div><p class="empty">${esc(err.message)}</p></div>`);
    }
  }
  if (body.dataset.doc === key) body.innerHTML = `<div class="sheet-wrap">${cards.join('')}</div>`;
}

function renderPackageDoc() {
  const body = $('docBody');
  body.dataset.doc = PACKAGE;
  const missing = (state.byDoc.get(PACKAGE) || []).filter(f => f.rule_id === 'PKG-01')
    .map(f => `<div class="missing"><span class="ficon oth">—</span>${esc(f.title)}</div>`).join('');
  const files = state.files.length ? state.files : ((state.data.manifest || {}).files || []).map(f => f.name);
  body.innerHTML = `<div class="pkg-files">${missing}${files.map(p =>
    `<div>${fileIcon(base(p))}<span>${esc(p)}</span></div>`).join('')}</div>`;
}

// ---------------------------------------------------------------------------------------------

async function saveReview(f, status) {
  const note = ($('note') || {}).value || '';
  const msg = $('savedMsg');
  if (msg) msg.textContent = 'Saving…';
  try {
    const res = await fetch('/api/review', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ finding_id: f.id, status, note }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'failed');
    state.reviews[f.id] = { status: data.status, note: data.note };
    renderTop();
    renderList();
    if ($('savedMsg')) $('savedMsg').textContent = 'Saved to review.json';
  } catch (err) {
    if (msg) msg.textContent = `Not saved: ${err.message}`;
  }
}

function renderRules() {
  const summaries = new Map((state.data.rule_summaries || []).map(s => [s.rule_id, s]));
  $('rulesBody').innerHTML = [...state.rules.values()].map(r => {
    const s = summaries.get(r.id) || {};
    return `<tr>
      <td><strong>${esc(r.id)}</strong><div class="muted">${esc(FAMILY_LABELS[r.family] || r.family || '')}</div></td>
      <td><strong>${esc(r.title)}</strong><div class="interp">${esc(r.interpretation || '')}</div></td>
      <td>${esc(r.source)}</td>
      <td class="n">${s.checked ?? '–'}</td><td class="n pass">${s.passed ?? '–'}</td>
      <td class="n ${s.failed ? 'fail' : ''}">${s.failed ?? '–'}</td><td class="n">${s.manual_checks ?? '–'}</td><td class="n">${s.alerts ?? '–'}</td>
    </tr>`;
  }).join('');
}

function renderPackage() {
  const m = state.data.manifest || {};
  $('filesList').innerHTML = (m.files || []).map(f =>
    `<div class="item"><div class="k">${esc(f.name)}</div><div class="v">${(f.bytes / 1e6).toFixed(2)} MB · sha256 ${esc((f.sha256 || '').slice(0, 12))}…</div></div>`).join('')
    || '<div class="item">None</div>';
  const ex = m.extraction || {};
  $('extractionList').innerHTML = Object.keys(ex).sort().map(k =>
    `<div class="item"><div class="k">${esc(k)}</div><div class="v">${esc(Object.entries(ex[k]).map(([a, b]) => `${a.replace(/_/g, ' ')}: ${b}`).join(' · '))}</div></div>`).join('')
    || '<div class="item">None</div>';
  const skipped = m.skipped_files || [];
  $('skippedList').innerHTML = skipped.length
    ? skipped.map(s => `<div class="item"><div class="k">${esc(s)}</div><div class="v">No reader for this file type yet</div></div>`).join('')
    : '<div class="item">None</div>';
}

function csvCell(v) {
  const s = String(v ?? '');
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function exportCsv() {
  const head = ['id', 'rule', 'family', 'verdict', 'severity', 'title', 'detail', 'suggested_action',
    'evidence', 'review_status', 'review_note', 'machine_generated'];
  const rows = state.filtered.map(f => [
    f.id, f.rule_id, FAMILY_LABELS[family(f)] || '', f.verdict, f.severity || '', f.title, f.detail,
    f.suggested_action,
    (f.evidence || []).map(r => {
      const e = evOf(r);
      return e ? `${String(r.role || '').replace(/_/g, ' ')}: ${locText(e.locator)} = ${e.text.slice(0, 80)}` : r.evidence_id;
    }).join(' | '),
    REVIEW_LABELS[reviewOf(f)], (state.reviews[f.id] || {}).note || '', 'yes',
  ]);
  const csv = [head, ...rows].map(r => r.map(csvCell).join(',')).join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' }));
  a.download = 'observations.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}

function showView(name) {
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('on', v.dataset.view === name));
  for (const v of ['review', 'rules', 'package']) $(`view-${v}`).hidden = v !== name;
  document.body.classList.toggle('other-view', name !== 'review');
}

function resetFilters(render = true) {
  $('searchInput').value = '';
  state.bucket = '';
  state.status = 'all';
  state.file = '';
  document.querySelectorAll('#statusSeg button').forEach(b => b.classList.toggle('on', b.dataset.status === 'all'));
  renderTree();
  if (render) renderList();
}

function bind() {
  document.querySelectorAll('.view').forEach(v => v.addEventListener('click', () => {
    showView(v.dataset.view);
    history.replaceState(null, '', v.dataset.view === 'review' ? `#${state.selectedId || ''}` : `#${v.dataset.view}`);
  }));
  $('tree').addEventListener('click', e => {
    const b = e.target.closest('.file');
    if (!b) return;
    state.file = b.dataset.file;
    state.bucket = '';
    renderTree();
    state.filtered = state.data.findings.filter(matches).sort(compare);
    if (state.file) openDoc(state.file);
    selectFirst();
  });
  $('sugList').addEventListener('click', e => {
    const card = e.target.closest('.sug');
    if (!card) return;
    const f = state.data.findings.find(x => x.id === card.dataset.id);
    const act = e.target.closest('[data-act]');
    if (act) { saveReview(f, reviewOf(f) === act.dataset.act ? 'draft' : act.dataset.act); return; }
    const chip = e.target.closest('[data-ev]');
    if (chip) { const ev = state.evidence.get(chip.dataset.ev); openDoc(docKey(ev), ev.id); return; }
    if (e.target.closest('textarea, details')) return;
    if (card.dataset.id !== state.selectedId) select(card.dataset.id);
  });
  $('sevChips').addEventListener('click', e => {
    const c = e.target.closest('.chip');
    if (!c) return;
    state.bucket = state.bucket === c.dataset.bucket ? '' : c.dataset.bucket;
    state.filtered = state.data.findings.filter(matches).sort(compare);
    selectFirst();
  });
  $('statusSeg').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    state.status = b.dataset.status;
    document.querySelectorAll('#statusSeg button').forEach(x => x.classList.toggle('on', x === b));
    state.filtered = state.data.findings.filter(matches).sort(compare);
    selectFirst();
  });
  $('searchInput').addEventListener('input', () => {
    state.filtered = state.data.findings.filter(matches).sort(compare);
    selectFirst();
  });
  $('prevSug').addEventListener('click', () => step(-1));
  $('nextSug').addEventListener('click', () => step(1));
  $('pagePrev').addEventListener('click', () => goPage(-1));
  $('pageNext').addEventListener('click', () => goPage(1));
  $('zoomIn').addEventListener('click', () => setZoom(1));
  $('zoomOut').addEventListener('click', () => setZoom(-1));
  $('docBody').addEventListener('scroll', updatePageNow, { passive: true });
  $('exportBtn').addEventListener('click', exportCsv);
  $('modelBtn').addEventListener('click', e => {
    e.stopPropagation();
    const menu = $('modelMenu');
    menu.hidden = !menu.hidden;
    $('modelBtn').setAttribute('aria-expanded', String(!menu.hidden));
  });
  document.addEventListener('click', e => { if (!e.target.closest('.model')) $('modelMenu').hidden = true; });
  window.addEventListener('hashchange', openFromHash);
  document.addEventListener('keydown', e => {
    if (e.target.closest('input, textarea, select') || $('view-review').hidden) return;
    const f = state.data.findings.find(x => x.id === state.selectedId);
    if (['ArrowDown', 'j'].includes(e.key)) { e.preventDefault(); step(1); }
    else if (['ArrowUp', 'k'].includes(e.key)) { e.preventDefault(); step(-1); }
    else if (f && e.key === 'a') saveReview(f, 'accepted');
    else if (f && e.key === 'r') saveReview(f, 'rejected');
    else if (f && e.key === 'i') saveReview(f, 'needs_info');
  });
}

// Deep links: #rules, #package, #<file name>, #<finding id>, #<finding id>:<evidence id>.
function openFromHash() {
  const [target, ev] = decodeURIComponent(location.hash.slice(1)).split(':');
  if (target === 'rules' || target === 'package') { showView(target); selectFirst(); return; }
  if (target && !target.startsWith('fi-') && (state.byDoc.has(target) || state.files.some(p => base(p) === target))) {
    state.file = target;
    state.filtered = state.data.findings.filter(matches).sort(compare);
    renderTree();
    openDoc(target);
    if (state.filtered.length) select(state.filtered[0].id, { doc: target });
    else renderList();
    return;
  }
  if (state.data.findings.some(f => f.id === target)) {
    const e = ev && state.evidence.get(ev);
    select(target, e ? { doc: docKey(e), ev: e.id } : {});
  } else selectFirst();
}

async function main() {
  try {
    const res = await fetch('/api/run', { cache: 'no-store' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Failed to load run');
    state.data = data;
    for (const ev of data.evidence || []) state.evidence.set(ev.id, ev);
    for (const r of (data.manifest && data.manifest.rules) || []) state.rules.set(r.id, r);
    state.reviews = data.reviews || {};
    if (data.sources_available) {
      const fr = await fetch('/api/files', { cache: 'no-store' });
      if (fr.ok) state.files = (await fr.json()).files || [];
    }
    buildIndex();
    renderTop(); renderModelMenu(); renderTree(); renderRules(); renderPackage(); bind();
    state.filtered = data.findings.filter(matches).sort(compare);
    openFromHash();
    if (new URLSearchParams(location.search).has('engines')) $('modelMenu').hidden = false;
  } catch (err) {
    $('crumb').textContent = 'Could not load run';
    emptyDoc('Load error', `${err.message}. Start the UI with nhai-review serve --out <run> --package <folder>.`);
  }
}

main();
