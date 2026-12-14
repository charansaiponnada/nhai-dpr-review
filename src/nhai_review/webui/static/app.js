// Local review UI. Reads /api/run, shows observations with their evidence, previews evidence in
// the source document (/api/source) and saves officer decisions (/api/review). No external calls.

const FAMILY_LABELS = {
  crossdoc: 'Cross-document',
  schedule: 'Technical schedules',
  estimate: 'Cost estimate',
  workbook: 'Workbook integrity',
  package: 'Completeness',
  extraction: 'Extraction',
};
const SEVERITY_LABELS = {
  critical: 'Critical',
  major: 'Major',
  minor: 'Minor',
  advisory: 'Advisory',
};
const REVIEW_LABELS = { draft: 'Not reviewed', accepted: 'Accepted', rejected: 'Rejected', needs_info: 'Needs info' };

const state = {
  data: null,
  evidence: new Map(),
  rules: new Map(),
  reviews: {},
  filtered: [],
  selectedId: null,
  family: '',
  bucket: '',
};

const $ = id => document.getElementById(id);
const els = {
  packageLine: $('packageLine'), strip: $('strip'), families: $('families'),
  search: $('searchInput'), reviewFilter: $('reviewFilter'), reset: $('resetBtn'),
  exportBtn: $('exportBtn'), count: $('resultCount'), list: $('findingsList'), detail: $('detail'),
  rulesBody: $('rulesBody'), filesList: $('filesList'), extractionList: $('extractionList'),
  skippedList: $('skippedList'),
};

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
const BUCKET_ORDER = ['critical', 'major', 'minor', 'advisory', 'manual', 'alert'];
const BUCKET_LABELS = { ...SEVERITY_LABELS, manual: 'Manual check', alert: 'Could not check' };

function reviewOf(f) { return (state.reviews[f.id] || {}).status || 'draft'; }

function locatorText(loc) {
  if (!loc) return '';
  if (loc.kind === 'pdf') return `${loc.document} · page ${loc.page}`;
  if (loc.kind === 'xlsx') return `${loc.document} · [${loc.sheet}] ${loc.cell || ''}`;
  if (loc.kind === 'pptx') return `${loc.document} · slide ${loc.slide}`;
  if (loc.kind === 'package') return 'Package file list';
  return loc.document || loc.kind || '';
}

function roleText(role) {
  return String(role || '').replace(/_/g, ' ');
}

// ---------------------------------------------------------------------------------------------

function renderHeader() {
  const m = state.data.manifest || {};
  const when = m.generated_at ? new Date(m.generated_at).toLocaleString() : '';
  const files = (m.files || []).length;
  els.packageLine.textContent = `${m.package || 'Package'} · ${files} files read · run ${when}`;
}

function renderStrip() {
  const counts = Object.fromEntries(BUCKET_ORDER.map(b => [b, 0]));
  for (const f of state.data.findings) counts[bucket(f)] += 1;
  const passed = (state.data.rule_summaries || []).reduce((a, r) => a + r.passed, 0);
  const cells = BUCKET_ORDER.map(b => `
    <button class="stat ${b} ${state.bucket === b ? 'on' : ''}" data-bucket="${b}">
      <span class="num">${counts[b]}</span><span class="lbl">${BUCKET_LABELS[b]}</span>
    </button>`).join('');
  els.strip.innerHTML = cells + `
    <div class="stat pass"><span class="num">${passed.toLocaleString()}</span><span class="lbl">Checks passed</span></div>`;
  els.strip.querySelectorAll('button.stat').forEach(b => b.addEventListener('click', () => {
    state.bucket = state.bucket === b.dataset.bucket ? '' : b.dataset.bucket;
    renderStrip();
    renderList();
  }));
}

function renderFamilies() {
  const counts = new Map();
  for (const f of state.data.findings) counts.set(family(f), (counts.get(family(f)) || 0) + 1);
  const order = ['crossdoc', 'schedule', 'estimate', 'workbook', 'package', 'extraction'];
  const chips = [['', 'All', state.data.findings.length]].concat(
    order.filter(k => counts.has(k)).map(k => [k, FAMILY_LABELS[k], counts.get(k)]));
  els.families.innerHTML = chips.map(([k, label, n]) =>
    `<button class="chip ${state.family === k ? 'on' : ''}" data-family="${k}">${esc(label)} <span>${n}</span></button>`).join('');
  els.families.querySelectorAll('.chip').forEach(c => c.addEventListener('click', () => {
    state.family = c.dataset.family;
    renderFamilies();
    renderList();
  }));
}

function matches(f) {
  if (state.family && family(f) !== state.family) return false;
  if (state.bucket && bucket(f) !== state.bucket) return false;
  if (els.reviewFilter.value && reviewOf(f) !== els.reviewFilter.value) return false;
  const q = els.search.value.trim().toLowerCase();
  if (!q) return true;
  const ev = (f.evidence || []).map(r => {
    const e = state.evidence.get(r.evidence_id);
    return e ? `${locatorText(e.locator)} ${e.text}` : '';
  }).join(' ');
  return [f.rule_id, f.title, f.detail, f.suggested_action, ev].join(' ').toLowerCase().includes(q);
}

function sortKey(f) {
  return [BUCKET_ORDER.indexOf(bucket(f)), f.rule_id, f.id];
}

function compare(a, b) {
  const ka = sortKey(a), kb = sortKey(b);
  for (let i = 0; i < ka.length; i++) {
    if (ka[i] < kb[i]) return -1;
    if (ka[i] > kb[i]) return 1;
  }
  return 0;
}

function renderList() {
  state.filtered = state.data.findings.filter(matches).sort(compare);
  els.count.textContent = `${state.filtered.length} of ${state.data.findings.length} observations`;
  if (!state.filtered.length) {
    els.list.innerHTML = '<p class="empty">No observations match these filters.</p>';
    renderDetail(null);
    return;
  }
  if (!state.filtered.some(f => f.id === state.selectedId)) state.selectedId = state.filtered[0].id;
  els.list.innerHTML = state.filtered.map(f => {
    const b = bucket(f), rv = reviewOf(f);
    const first = (f.evidence || []).map(r => state.evidence.get(r.evidence_id)).find(Boolean);
    return `<button class="card ${f.id === state.selectedId ? 'active' : ''}" data-id="${f.id}">
      <span class="sev ${b}" title="${esc(BUCKET_LABELS[b])}"></span>
      <span class="card-body">
        <span class="card-meta"><span class="rule">${esc(f.rule_id)}</span>
          <span class="tag ${b}">${esc(BUCKET_LABELS[b])}</span>
          ${rv !== 'draft' ? `<span class="rv ${rv}">${esc(REVIEW_LABELS[rv])}</span>` : ''}</span>
        <span class="card-title">${esc(f.title)}</span>
        ${first ? `<span class="card-loc">${esc(locatorText(first.locator))}</span>` : ''}
      </span>
    </button>`;
  }).join('');
  els.list.querySelectorAll('.card').forEach(c => c.addEventListener('click', () => select(c.dataset.id)));
  renderDetail(state.filtered.find(f => f.id === state.selectedId));
}

function select(id) {
  state.selectedId = id;
  history.replaceState(null, '', `#${id}`);
  els.list.querySelectorAll('.card').forEach(c => c.classList.toggle('active', c.dataset.id === id));
  const card = els.list.querySelector(`.card[data-id="${id}"]`);
  if (card) card.scrollIntoView({ block: 'nearest' });
  renderDetail(state.filtered.find(f => f.id === id));
}

function renderDetail(f) {
  if (!f) { els.detail.innerHTML = '<p class="empty">Select an observation.</p>'; return; }
  const b = bucket(f), rule = state.rules.get(f.rule_id) || {};
  const review = state.reviews[f.id] || { status: 'draft', note: '' };
  const evidence = (f.evidence || []).map((ref, i) => {
    const ev = state.evidence.get(ref.evidence_id);
    if (!ev) return `<div class="ev missing">Evidence ${esc(ref.evidence_id)} is missing</div>`;
    const canPreview = state.data.sources_available && ['pdf', 'xlsx', 'package'].includes(ev.locator.kind);
    return `<div class="ev">
      <div class="ev-head">
        <span class="ev-role">${esc(roleText(ref.role))}</span>
        <span class="ev-loc">${esc(locatorText(ev.locator))}</span>
        ${canPreview ? `<button class="link" data-preview="${esc(ev.id)}" data-slot="slot-${i}">Show in source</button>` : ''}
      </div>
      <div class="ev-text">${esc(ev.text)}</div>
      <div class="ev-method">${esc(ev.method)} · confidence ${esc(ev.confidence)}</div>
      <div class="ev-preview" id="slot-${i}"></div>
    </div>`;
  }).join('');
  els.detail.innerHTML = `
    <div class="d-meta">
      <span class="rule">${esc(f.rule_id)}</span>
      <span class="tag ${b}">${esc(BUCKET_LABELS[b])}</span>
      <span class="muted">${esc(FAMILY_LABELS[family(f)] || '')}</span>
      <span class="machine">Machine-generated · draft</span>
    </div>
    <h2>${esc(f.title)}</h2>
    ${f.detail ? `<p class="d-detail">${esc(f.detail)}</p>` : ''}
    ${rule.title ? `<div class="d-block"><h4>Rule</h4><p><strong>${esc(rule.title)}.</strong> ${esc(rule.interpretation || '')}
      <span class="muted">Threshold source: ${esc(rule.source || '')}.</span></p></div>` : ''}
    ${f.suggested_action ? `<div class="d-block"><h4>Suggested action</h4><p>${esc(f.suggested_action)}</p></div>` : ''}
    <div class="d-block"><h4>Evidence (${(f.evidence || []).length})</h4>${evidence || '<p class="muted">None</p>'}</div>
    <div class="d-block review">
      <h4>Officer review</h4>
      <div class="seg" role="radiogroup">
        ${['accepted', 'rejected', 'needs_info', 'draft'].map(s =>
          `<button class="seg-btn ${review.status === s ? 'on' : ''} ${s}" data-status="${s}">${esc(s === 'draft' ? 'Clear' : REVIEW_LABELS[s])}</button>`).join('')}
      </div>
      <textarea id="reviewNote" rows="2" placeholder="Note for the record (optional)">${esc(review.note || '')}</textarea>
      <div class="review-foot"><span id="reviewMsg" class="muted"></span></div>
    </div>`;
  els.detail.querySelectorAll('[data-preview]').forEach(btn => btn.addEventListener('click', () => preview(btn)));
  els.detail.querySelectorAll('.seg-btn').forEach(btn => btn.addEventListener('click', () => saveReview(f, btn.dataset.status)));
}

async function preview(btn) {
  const slot = document.getElementById(btn.dataset.slot);
  if (slot.dataset.loaded) { slot.innerHTML = ''; delete slot.dataset.loaded; btn.textContent = 'Show in source'; return; }
  slot.dataset.loaded = '1';
  btn.textContent = 'Hide source';
  const ev = state.evidence.get(btn.dataset.preview);
  const url = `/api/source?id=${encodeURIComponent(ev.id)}`;
  if (ev.locator.kind === 'pdf') {
    slot.innerHTML = `<div class="loading">Rendering page ${esc(ev.locator.page)}…</div>`;
    const img = new Image();
    img.alt = `${ev.locator.document} page ${ev.locator.page}`;
    img.onload = () => { slot.innerHTML = ''; slot.appendChild(img); };
    img.onerror = () => { slot.innerHTML = '<div class="muted">Could not render this page.</div>'; };
    img.src = url;
    return;
  }
  slot.innerHTML = '<div class="loading">Reading source…</div>';
  try {
    const res = await fetch(url, { cache: 'no-store' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'failed');
    if (data.kind === 'package') {
      slot.innerHTML = `<ul class="files">${data.files.map(n => `<li>${esc(n)}</li>`).join('')}</ul>`;
      return;
    }
    const [frow, fcol] = data.focus;
    slot.innerHTML = `<div class="sheet-name">[${esc(data.sheet)}] around ${esc(data.cell)}</div>
      <div class="grid-wrap"><table class="grid"><thead><tr><th></th>${data.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
      <tbody>${data.rows.map(([r, vals]) => `<tr><th>${r}</th>${vals.map((v, i) =>
        `<td class="${r === frow && i === fcol ? 'focus' : ''}">${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  } catch (err) {
    slot.innerHTML = `<div class="muted">${esc(err.message)}</div>`;
  }
}

async function saveReview(f, status) {
  const note = document.getElementById('reviewNote').value;
  const msg = document.getElementById('reviewMsg');
  msg.textContent = 'Saving…';
  try {
    const res = await fetch('/api/review', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ finding_id: f.id, status, note }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'failed');
    state.reviews[f.id] = { status: data.status, note: data.note };
    renderList();
    document.getElementById('reviewMsg').textContent = 'Saved to review.json';
  } catch (err) {
    msg.textContent = `Not saved: ${err.message}`;
  }
}

// ---------------------------------------------------------------------------------------------

function renderRules() {
  const summaries = new Map((state.data.rule_summaries || []).map(s => [s.rule_id, s]));
  const rules = [...state.rules.values()];
  els.rulesBody.innerHTML = rules.map(r => {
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
  els.filesList.innerHTML = (m.files || []).map(f =>
    `<div class="item"><div class="k">${esc(f.name)}</div><div class="v">${(f.bytes / 1e6).toFixed(2)} MB · sha256 ${esc((f.sha256 || '').slice(0, 12))}…</div></div>`).join('')
    || '<div class="item">None</div>';
  const ex = m.extraction || {};
  els.extractionList.innerHTML = Object.keys(ex).sort().map(k =>
    `<div class="item"><div class="k">${esc(k)}</div><div class="v">${esc(Object.entries(ex[k]).map(([a, b]) => `${a.replace(/_/g, ' ')}: ${b}`).join(' · '))}</div></div>`).join('')
    || '<div class="item">None</div>';
  const skipped = m.skipped_files || [];
  els.skippedList.innerHTML = skipped.length
    ? skipped.map(s => `<div class="item"><div class="k">${esc(s)}</div><div class="v">No reader for this file type yet</div></div>`).join('')
    : '<div class="item">None</div>';
}

// ---------------------------------------------------------------------------------------------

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
      const e = state.evidence.get(r.evidence_id);
      return e ? `${roleText(r.role)}: ${locatorText(e.locator)} = ${e.text.slice(0, 80)}` : r.evidence_id;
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

function showTab(name) {
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x.dataset.tab === name));
  document.querySelectorAll('.tabpanel').forEach(p => { p.hidden = p.id !== `tab-${name}`; });
}

// Deep links: #rules, #package, #<finding id>, #<finding id>:source[:n] (opens evidence n's preview).
function openFromHash() {
  const [target, action, n] = decodeURIComponent(location.hash.slice(1)).split(':');
  if (target === 'rules' || target === 'package') { showTab(target); return; }
  if (!state.filtered.some(f => f.id === target)) return;
  select(target);
  window.scrollTo(0, 0);
  const btn = els.detail.querySelector(`[data-slot="slot-${Number(n) || 0}"]`);
  if (action === 'source' && btn) preview(btn);
}

function bind() {
  document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => showTab(t.dataset.tab)));
  els.search.addEventListener('input', renderList);
  els.reviewFilter.addEventListener('change', renderList);
  els.reset.addEventListener('click', () => {
    els.search.value = ''; els.reviewFilter.value = ''; state.family = ''; state.bucket = '';
    renderStrip(); renderFamilies(); renderList();
  });
  els.exportBtn.addEventListener('click', exportCsv);
  els.list.addEventListener('keydown', e => {
    if (!['ArrowDown', 'ArrowUp', 'j', 'k'].includes(e.key)) return;
    e.preventDefault();
    const i = state.filtered.findIndex(f => f.id === state.selectedId);
    const next = state.filtered[Math.max(0, Math.min(state.filtered.length - 1, i + (['ArrowDown', 'j'].includes(e.key) ? 1 : -1)))];
    if (next) select(next.id);
  });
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
    renderHeader(); renderStrip(); renderFamilies(); renderRules(); renderPackage(); bind(); renderList(); openFromHash();
  } catch (err) {
    els.packageLine.textContent = 'Could not load run';
    els.detail.innerHTML = `<h2>Load error</h2><p>${esc(err.message)}</p>
      <p>Start the UI with <code>nhai-review serve --out out --package &lt;folder&gt;</code>.</p>`;
  }
}

main();
