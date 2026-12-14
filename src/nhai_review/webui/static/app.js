// Local review UI: package files | source document | suggestions.
// Reads /api/run, shows each file with its evidence highlighted (/api/doc, /api/page, /api/source)
// and saves officer decisions (/api/review). No external calls, no external assets.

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

// Lucide-style icons (24px grid, stroke), drawn inline so nothing is fetched.
const ICONS = {
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronUp: '<path d="m18 15-6-6-6 6"/>',
  chevronLeft: '<path d="m15 18-6-6 6-6"/>',
  chevronRight: '<path d="m9 18 6-6-6-6"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  help: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8M12 17v4"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  fileText: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8M16 13H8M16 17H8"/>',
  sheet: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/>',
  map: '<path d="M14.1 6.3 9 3.5 3.6 5.6A1 1 0 0 0 3 6.5v13l6-2.5 6 3 5.4-2.1a1 1 0 0 0 .6-.9v-13L15 6.3"/><path d="M9 3.5v13.5M15 6.3V20"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  layers: '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
  package: '<path d="m7.5 4.3 9 5.1"/><path d="M21 8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4a2 2 0 0 0 1-1.7Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.7 9a1 1 0 0 1-.6 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.6 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  cpu: '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  panelLeft: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/>',
  listChecks: '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8M13 12h8M13 18h8"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  minus: '<path d="M5 12h14"/>',
  checkCircle: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  book: '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
  alert: '<path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3"/><path d="M12 9v4M12 17h.01"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  table: '<path d="M12 3v18"/><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 9h18M3 15h18"/>',
  bot: '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2M20 14h2M15 13v2M9 13v2"/>',
};
const svg = name => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
const icon = (name, cls = '') => `<span class="ico ${cls}">${svg(name)}</span>`;
function hydrateIcons(root = document) {
  root.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = svg(el.dataset.icon); el.removeAttribute('data-icon'); });
}

const state = {
  data: null, evidence: new Map(), rules: new Map(), reviews: {}, files: [],
  byDoc: new Map(), evFindings: new Map(), docCache: new Map(),
  file: '', doc: null, selectedId: null, expanded: true, status: 'all', bucket: '', zoom: 3, filtered: [],
};

const $ = id => document.getElementById(id);
const narrow = () => matchMedia('(max-width: 960px)').matches;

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
function kindOf(name) {
  if (name === '') return 'all';
  if (name === PACKAGE) return 'pkg';
  const ext = name.split('.').pop().toLowerCase();
  if (ext === 'pdf') return 'pdf';
  if (ext.startsWith('xls')) return 'xls';
  if (ext === 'kmz' || ext === 'kml') return 'kmz';
  return 'oth';
}
function ftype(name) {
  const k = kindOf(name);
  const ic = { all: 'layers', pkg: 'package', pdf: 'fileText', xls: 'sheet', kmz: 'map', oth: 'file' }[k];
  return `<span class="ftype ${k}">${svg(ic)}</span>`;
}
const base = p => p.split('/').pop();
function countBadge(fs) {
  return fs.length ? `<span class="count b-${worst(fs)}"><i class="dot"></i>${fs.length}</span>` : '';
}

// ---------------------------------------------------------------------------------------------
// Theme

const darkQuery = matchMedia('(prefers-color-scheme: dark)');
function themePref() { return localStorage.getItem('dpr-theme') || 'system'; }
function applyTheme(pref) {
  localStorage.setItem('dpr-theme', pref);
  const dark = pref === 'dark' || (pref === 'system' && darkQuery.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.querySelectorAll('#themeSeg button').forEach(b => {
    b.classList.toggle('on', b.dataset.theme === pref);
    b.setAttribute('aria-checked', String(b.dataset.theme === pref));
  });
}

// ---------------------------------------------------------------------------------------------
// Toasts and dialogs

function toast({ title, desc = '', tone = 'ok', iconName = 'checkCircle', action = null }) {
  const el = document.createElement('div');
  el.className = 'toast';
  el.style.setProperty('--c', `var(--${tone})`);
  el.innerHTML = `${icon(iconName)}<div class="t">${esc(title)}${desc ? `<small>${esc(desc)}</small>` : ''}</div>
    ${action ? `<button class="btn outline sm">${esc(action.label)}</button>` : ''}`;
  const close = () => { el.classList.add('out'); setTimeout(() => el.remove(), 180); };
  if (action) el.querySelector('button').addEventListener('click', () => { close(); action.fn(); });
  $('toasts').appendChild(el);
  setTimeout(close, action ? 9000 : 4000);
}

function confirmDialog(title, text, okLabel) {
  return new Promise(resolve => {
    $('dlgTitle').textContent = title;
    $('dlgText').textContent = text;
    $('dlgOk').textContent = okLabel;
    $('dialog').hidden = false;
    $('dlgCancel').focus();
    const done = ok => {
      $('dialog').hidden = true;
      $('dlgOk').onclick = $('dlgCancel').onclick = $('dialog').onkeydown = null;
      resolve(ok);
    };
    $('dlgOk').onclick = () => done(true);
    $('dlgCancel').onclick = () => done(false);
    $('dialog').onclick = e => { if (e.target === $('dialog')) done(false); };
    $('dialog').onkeydown = e => { if (e.key === 'Escape') done(false); };
  });
}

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
  const pct = total ? Math.round(done / total * 100) : 0;
  $('progress').innerHTML = `<span class="num">${done} of ${total} reviewed</span><span class="bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pct}%"></i></span>`;
  const passed = (state.data.rule_summaries || []).reduce((a, r) => a + r.passed, 0);
  $('stRun').textContent = `${total} observations · ${passed.toLocaleString()} checks passed · ${state.rules.size} rules`;
  $('engineCount').textContent = `${state.rules.size} rules`;
  renderStats(done, total, passed);
}

function renderStats(done, total, passed) {
  const pct = total ? done / total : 0;
  const r = 22, c = 2 * Math.PI * r;
  $('stats').innerHTML = `
    <div class="ring" aria-label="${Math.round(pct * 100)}% reviewed">
      <svg viewBox="0 0 52 52"><circle class="track" cx="26" cy="26" r="${r}"/><circle class="val" cx="26" cy="26" r="${r}" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - pct)}"/></svg>
      <span>${Math.round(pct * 100)}%</span>
    </div>
    <dl>
      <dt>Reviewed</dt><dd>${done} / ${total}</dd>
      <dt>Checks passed</dt><dd>${passed.toLocaleString()}</dd>
      <dt>Rules</dt><dd>${state.rules.size}</dd>
    </dl>`;
}

function renderEngineMenu() {
  $('engineMenu').innerHTML = `
    <div class="menu-label">Decides verdicts</div>
    <div class="menu-item active" role="menuitemradio" aria-checked="true">
      <span class="mi-icon">${icon('shield')}</span>
      <div><div class="mi-name">Rules engine <span class="pill ok">Active</span></div>
      <div class="mi-desc">${state.rules.size} rule packs. Deterministic: the same package always gives the same findings, each with evidence.</div></div>
      ${icon('check')}
    </div>
    <div class="menu-sep"></div>
    <div class="menu-label">Assists (optional)</div>
    <div class="menu-item disabled" role="menuitemradio" aria-checked="false" aria-disabled="true">
      <span class="mi-icon">${icon('cpu')}</span>
      <div><div class="mi-name">Local LLM <span class="pill">Not configured</span></div>
      <div class="mi-desc">An OpenAI-compatible model on this machine (for example llama.cpp or Ollama). It may extract text and word suggestions, never set a verdict or severity.</div></div>
    </div>
    <div class="menu-sep"></div>
    <div class="menu-foot">${icon('lock')}Runs locally. No document leaves this machine.</div>`;
}

function renderTree() {
  const names = new Set(state.files);
  const known = new Set(state.files.map(base));
  for (const d of state.byDoc.keys()) if (d !== PACKAGE && !known.has(d)) names.add(d);
  for (const f of (state.data.manifest || {}).files || []) if (!known.has(f.name)) names.add(f.name);

  const item = (key, label, cls = '') => {
    const fs = key === '' ? state.data.findings : (state.byDoc.get(key) || []);
    return `<button class="file ${cls} ${state.file === key ? 'on' : ''} ${state.doc === key && key ? 'open' : ''}" data-file="${esc(key)}" title="${esc(label)}">
      ${ftype(key === '' || key === PACKAGE ? key : label)}<span class="name">${esc(label)}</span>${countBadge(fs)}</button>`;
  };
  $('sideNav').innerHTML = item('', 'All observations') + (state.byDoc.has(PACKAGE) ? item(PACKAGE, 'Package checks') : '');
  const folders = new Map();
  for (const p of [...names].sort((a, b) => a.localeCompare(b))) {
    const i = p.lastIndexOf('/');
    const dir = i < 0 ? '' : p.slice(0, i);
    if (!folders.has(dir)) folders.set(dir, []);
    folders.get(dir).push(p);
  }
  let html = '';
  for (const [dir, paths] of [...folders].sort((a, b) => a[0].localeCompare(b[0]))) {
    if (dir) html += `<div class="folder">${icon('chevronDown')}${esc(dir)}</div>`;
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
  return [f.id, f.rule_id, f.title, f.detail, f.suggested_action, ev].join(' ').toLowerCase().includes(q);
}

function compare(a, b) {
  return rank(bucket(a)) - rank(bucket(b)) || a.rule_id.localeCompare(b.rule_id) || a.id.localeCompare(b.id);
}

function refilter() { state.filtered = state.data.findings.filter(matches).sort(compare); }

function renderChips() {
  const scope = state.data.findings.filter(f => !state.file || docsOf(f).includes(state.file));
  const counts = Object.fromEntries(BUCKET_ORDER.map(b => [b, 0]));
  for (const f of scope) counts[bucket(f)] += 1;
  $('sevChips').innerHTML = BUCKET_ORDER.filter(b => counts[b]).map(b =>
    `<button class="pill fpill b-${b} ${state.bucket === b ? 'on' : ''}" data-bucket="${b}" aria-pressed="${state.bucket === b}"><i class="dot"></i>${BUCKET_LABELS[b]} <b>${counts[b]}</b></button>`).join('');
}

function cardHtml(f) {
  const b = bucket(f), rv = reviewOf(f), active = f.id === state.selectedId, open = active && state.expanded;
  const first = (f.evidence || []).map(evOf).find(Boolean);
  const status = rv !== 'draft' ? `<span class="pill sev rv-pill ${rv}">${REVIEW_LABELS[rv]}</span>` : '';
  const ref = first
    ? `<div class="sug-ref">${ftype(docKey(first) === PACKAGE ? PACKAGE : first.locator.document || '')}<span class="t">${esc(first.locator.kind === 'package' ? 'Package file list' : first.locator.document)}</span>${first.locator.kind !== 'package' ? `<span class="pill">${esc(shortLoc(first.locator))}</span>` : ''}</div>`
    : '';
  let body = '';
  if (open) {
    const rule = state.rules.get(f.rule_id) || {};
    const review = state.reviews[f.id] || { status: 'draft', note: '' };
    const chips = (f.evidence || []).map(r => {
      const e = evOf(r);
      if (!e) return `<span class="ev-chip">missing ${esc(r.evidence_id)}</span>`;
      return `<button class="ev-chip" data-ev="${esc(e.id)}" title="Show in source: ${esc(locText(e.locator))}">
        <span class="r">${esc(String(r.role || '').replace(/_/g, ' '))}</span><span>${esc(shortLoc(e.locator))}</span><span class="v">${esc(e.text)}</span></button>`;
    }).join('');
    const act = (s, label, ic) => `<button class="act ${s} ${review.status === s ? 'on' : ''}" data-act="${s}" aria-pressed="${review.status === s}">${icon(ic)}${label}</button>`;
    body = `<div class="sug-body">
      <details class="coll" open>
        <summary>${icon('book')}Evidence &amp; explanation<span class="chev">${svg('chevronDown')}</span></summary>
        <div class="coll-body">
          ${f.detail ? `<p class="sug-detail">${esc(f.detail)}</p>` : ''}
          <div class="ev-chips">${chips}</div>
          ${rule.title ? `<p class="why"><strong>${esc(rule.title)}.</strong> ${esc(rule.interpretation || '')} Threshold source: ${esc(rule.source || '')}.</p>` : ''}
        </div>
      </details>
      ${f.suggested_action ? `<div class="change"><div class="change-h">${icon('checkCircle')}Suggested correction</div><p>${esc(f.suggested_action)}</p></div>` : ''}
      <div class="actions">${act('accepted', 'Accept', 'check')}${act('rejected', 'Reject', 'x')}${act('needs_info', 'Needs info', 'help')}</div>
      <textarea class="note" id="note" placeholder="Reviewer note (optional)" aria-label="Reviewer note">${esc(review.note || '')}</textarea>
      <div class="machine"><span>${icon('bot')}Machine-generated · ${review.status === 'draft' ? 'draft' : 'reviewed'}</span><span id="savedMsg"></span></div>
    </div>`;
  }
  return `<article class="sug b-${b} ${active ? 'active' : ''}" data-id="${esc(f.id)}" aria-expanded="${open}">
    <div class="sug-main">
      <div class="sug-top"><span class="fid">${esc(f.id)}</span><span class="rule">${esc(f.rule_id)}</span>
        <span class="pill sev">${BUCKET_LABELS[b]}</span><span>${esc(FAMILY_LABELS[family(f)] || '')}</span>
        ${status}<span class="chev" data-toggle>${svg('chevronDown')}</span></div>
      <div class="sug-title">${esc(f.title)}</div>
      ${ref}
    </div>
    ${body}
  </article>`;
}

function renderList() {
  refilter();
  $('sugCount').textContent = state.filtered.length;
  $('sugToggleCount').textContent = state.filtered.length;
  renderChips();
  if (!state.filtered.length) {
    $('sugList').innerHTML = `<p class="empty">${state.file && !(state.byDoc.get(state.file) || []).length ? 'No observations point to this file.' : 'No suggestions match these filters.'}</p>`;
    $('sugPos').textContent = '';
    return;
  }
  $('sugList').innerHTML = state.filtered.map(cardHtml).join('');
  const i = state.filtered.findIndex(f => f.id === state.selectedId);
  $('sugPos').textContent = i < 0 ? `${state.filtered.length}` : `${i + 1} of ${state.filtered.length}`;
  const card = $('sugList').querySelector('.sug.active');
  if (card) card.scrollIntoView({ block: 'nearest' });
}

// Select a finding: show it in the list and its evidence in the document pane.
function select(id, opts = {}) {
  const f = state.data.findings.find(x => x.id === id);
  if (!f) return;
  if (state.selectedId !== id) state.expanded = true;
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

function openFile(key) {
  state.file = key;
  state.bucket = '';
  refilter();
  renderTree();
  if (key) openDoc(key);
  if (state.filtered.length) {
    if (!state.filtered.some(f => f.id === state.selectedId)) select(state.filtered[0].id, key ? { doc: key } : {});
    else renderList();
  } else { state.selectedId = null; renderList(); }
  document.body.classList.remove('files-open');
}

// ---------------------------------------------------------------------------------------------
// Document pane

function emptyDoc(big, small, ic = 'file') {
  $('docBody').dataset.doc = '';
  $('docBody').innerHTML = `<div class="doc-empty"><div>${icon(ic)}<div class="big">${esc(big)}</div>${esc(small || '')}</div></div>`;
}

function fileBytes(name) {
  const f = ((state.data.manifest || {}).files || []).find(x => x.name === name);
  if (!f) return '';
  return f.bytes >= 1e6 ? `${(f.bytes / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(f.bytes / 1e3))} KB`;
}

function setDocHead(name, info) {
  $('docTitle').innerHTML = name ? `${ftype(name)}<span class="name">${esc(name === PACKAGE ? 'Package file list' : name)}</span>` : '';
  const pdf = info && info.kind === 'pdf';
  $('pager').hidden = !pdf;
  $('zoom').hidden = !pdf;
  $('pageTotal').textContent = pdf ? info.pages.length : '';
  const fs = name ? (state.byDoc.get(name) || []) : [];
  const meta = [];
  if (name && name !== PACKAGE) {
    if (info && info.kind === 'pdf') meta.push(`${info.pages.length} page${info.pages.length === 1 ? '' : 's'}`);
    if (info && info.kind === 'xlsx') meta.push(`${info.sheets.length} sheet${info.sheets.length === 1 ? '' : 's'}`);
    const size = fileBytes(name);
    if (size) meta.push(size);
  }
  $('docMeta').innerHTML = name
    ? meta.map(m => `<span class="pill">${esc(m)}</span>`).join('') +
      `<span class="pill ${fs.length ? `sev b-${worst(fs)}` : ''}">${fs.length} observation${fs.length === 1 ? '' : 's'}</span>`
    : '';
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
  if (!name) { emptyDoc('Select a file or a suggestion', 'Evidence is highlighted in the source document.', 'layers'); return; }
  if (name === PACKAGE) { renderPackageDoc(); return; }
  if (!state.data.sources_available) {
    emptyDoc('Source files are not attached', 'Start the UI with: nhai-review serve --out <run> --package <folder>', 'alert');
    return;
  }
  let info;
  try {
    if (!state.docCache.has(name)) {
      $('docBody').dataset.doc = '';
      $('docBody').innerHTML = kindOf(name) === 'xls'
        ? '<div class="sheet-wrap"><div class="sk sk-card" style="height:260px"></div></div>'
        : '<div class="pages"><div class="sk sk-page"></div></div>';
    }
    info = await loadDoc(name);
  } catch (err) {
    emptyDoc(`Could not open ${name}`, err.message, 'alert');
    return;
  }
  if (state.doc !== name) return;
  setDocHead(name, info);
  if (info.kind === 'pdf') renderPdf(name, info, evId);
  else if (info.kind === 'xlsx') renderSheets(name, info, evId);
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
    el.className = `mark b-${worst(fs)}${fs.some(f => f.id === state.selectedId) ? ' on' : ''}`;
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

function flashCell(evId) {
  const ev = state.evidence.get(evId);
  if (!ev || ev.locator.kind !== 'xlsx') return;
  const card = [...$('docBody').querySelectorAll('.sheet-card')].find(c => c.dataset.sheet === ev.locator.sheet);
  const td = card && card.querySelector(`td[data-cell="${CSS.escape(ev.locator.cell)}"]`);
  const el = td || card;
  if (!el) return;
  el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' });
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
}

async function renderSheets(name, info, evId) {
  const body = $('docBody');
  const key = `${name}#${state.selectedId}`;
  if (body.dataset.doc === key) { if (evId) flashCell(evId); return; }
  const f = state.data.findings.find(x => x.id === state.selectedId);
  const mine = f ? (f.evidence || []).map(r => ({ ref: r, ev: evOf(r) })).filter(x => x.ev && x.ev.locator.document === name && x.ev.locator.kind === 'xlsx') : [];
  body.dataset.doc = key;
  if (!mine.length) {
    const rows = (state.byDoc.get(name) || []).slice().sort(compare);
    body.innerHTML = `<div class="sheet-wrap"><div class="cell-list">${rows.map(x => {
      const e = (x.evidence || []).map(evOf).find(e => e && e.locator.document === name);
      return `<button data-id="${esc(x.id)}" class="b-${bucket(x)}"><i class="dot"></i><span class="rule">${esc(x.rule_id)}</span><span>${esc(x.title)}</span><span class="grow"></span><span class="pill">${esc(e ? shortLoc(e.locator) : '')}</span></button>`;
    }).join('') || '<p class="empty">No observations point to this workbook.</p>'}</div></div>`;
    body.querySelectorAll('.cell-list button').forEach(b => b.addEventListener('click', () => select(b.dataset.id, { doc: name })));
    return;
  }
  // One window per sheet, centred on the first cited cell; every cited cell in it is outlined.
  const sheets = [];
  for (const x of mine) if (!sheets.some(s => s.sheet === x.ev.locator.sheet)) sheets.push({ sheet: x.ev.locator.sheet, first: x.ev });
  body.innerHTML = '<div class="sheet-wrap"><div class="sk sk-card" style="height:260px"></div></div>';
  const cited = new Set(mine.map(x => x.ev.locator.sheet));
  const b = bucket(f);
  const cards = [];
  for (const s of sheets) {
    try {
      const res = await fetch(`/api/source?id=${encodeURIComponent(s.first.id)}`, { cache: 'no-store' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'failed');
      const here = mine.filter(x => x.ev.locator.sheet === s.sheet);
      const cells = new Map(here.map(x => [x.ev.locator.cell, x]));
      const grid = `<table class="grid"><thead><tr><th></th>${data.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
        <tbody>${data.rows.map(([r, vals]) => `<tr><th>${r}</th>${vals.map((v, i) => {
          const cell = `${data.columns[i]}${r}`;
          const hit = cells.get(cell);
          return `<td data-cell="${cell}" class="${hit ? `ev b-${b}` : ''} ${cell === s.first.locator.cell ? 'focus' : ''}" ${hit ? `title="${esc(String(hit.ref.role || '').replace(/_/g, ' '))} · ${cell}" data-ev="${esc(hit.ev.id)}"` : ''}>${esc(v)}</td>`;
        }).join('')}</tr>`).join('')}</tbody></table>`;
      const roles = here.map(x => `<button class="pill b-${b}" data-ev="${esc(x.ev.id)}">${esc(String(x.ref.role || '').replace(/_/g, ' '))} ${esc(x.ev.locator.cell)}</button>`).join('');
      const tabs = info.sheets.map(n => `<span class="${n === s.sheet ? 'on' : ''} ${cited.has(n) ? 'cited' : ''}" title="${cited.has(n) ? 'Has cited cells' : ''}">${esc(n)}</span>`).join('');
      cards.push(`<div class="sheet-card" data-sheet="${esc(s.sheet)}"><div class="sc-head">${icon('table')}${esc(s.sheet)}<div class="sc-roles">${roles}</div></div>
        <div class="grid-wrap">${grid}</div><div class="sheet-tabs">${tabs}</div></div>`);
    } catch (err) {
      cards.push(`<div class="sheet-card"><div class="sc-head">${esc(s.sheet)}</div><p class="empty">${esc(err.message)}</p></div>`);
    }
  }
  if (body.dataset.doc !== key) return;
  body.innerHTML = `<div class="sheet-wrap">${cards.join('')}</div>`;
  body.querySelectorAll('[data-ev]').forEach(el => el.addEventListener('click', () => flashCell(el.dataset.ev)));
  flashCell(evId || (mine[0] && mine[0].ev.id));
}

function renderPackageDoc() {
  const body = $('docBody');
  body.dataset.doc = PACKAGE;
  const missing = (state.byDoc.get(PACKAGE) || []).filter(f => f.rule_id === 'PKG-01')
    .map(f => `<div class="missing">${icon('alert')}${esc(f.title)}</div>`).join('');
  const files = state.files.length ? state.files : ((state.data.manifest || {}).files || []).map(f => f.name);
  body.innerHTML = `<div class="pkg-files">${missing}${files.map(p =>
    `<div>${ftype(base(p))}<span>${esc(p)}</span></div>`).join('')}</div>`;
}

// ---------------------------------------------------------------------------------------------
// Review decisions

async function saveReview(f, status, note) {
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
    return true;
  } catch (err) {
    toast({ title: 'Not saved', desc: err.message, tone: 'danger', iconName: 'alert' });
    return false;
  }
}

async function decide(f, status) {
  const prev = { status: 'draft', note: '', ...(state.reviews[f.id] || {}) };
  const noteEl = f.id === state.selectedId ? $('note') : null;
  const note = noteEl ? noteEl.value : prev.note;
  if (status === prev.status) {
    const ok = await confirmDialog('Clear this decision?',
      `${f.rule_id} "${f.title}" goes back to Open. The note is kept.`, 'Clear decision');
    if (!ok) return;
    status = 'draft';
  }
  if (!(await saveReview(f, status, note))) return;
  const tone = { accepted: 'ok', rejected: 'danger', needs_info: 'manual', draft: 'alert' }[status];
  toast({
    title: status === 'draft' ? 'Decision cleared' : `Marked ${REVIEW_LABELS[status].toLowerCase()}`,
    desc: `${f.rule_id} · saved to review.json`,
    tone,
    iconName: status === 'rejected' ? 'x' : status === 'needs_info' ? 'help' : 'checkCircle',
    action: { label: 'Undo', fn: () => saveReview(f, prev.status, prev.note).then(ok => ok && toast({ title: 'Restored', desc: f.rule_id, tone: 'alert', iconName: 'undo' })) },
  });
}

// ---------------------------------------------------------------------------------------------
// Rules and package views

function renderRules() {
  const summaries = new Map((state.data.rule_summaries || []).map(s => [s.rule_id, s]));
  $('rulesBody').innerHTML = [...state.rules.values()].map(r => {
    const s = summaries.get(r.id) || {};
    return `<tr>
      <td><strong>${esc(r.id)}</strong><div class="muted">${esc(FAMILY_LABELS[r.family] || r.family || '')}</div></td>
      <td><strong>${esc(r.title)}</strong><div class="interp">${esc(r.interpretation || '')}</div></td>
      <td><span class="pill">${esc(r.source)}</span></td>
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
  toast({ title: `Exported ${rows.length} observations`, desc: 'observations.csv', iconName: 'download' });
}

// ---------------------------------------------------------------------------------------------
// Command palette (Ctrl/Cmd + K)

const palette = { items: [], index: 0 };

function openPalette() {
  $('palette').hidden = false;
  $('cmdInput').value = '';
  renderPalette();
  $('cmdInput').focus();
}
function closePalette() { $('palette').hidden = true; }

function renderPalette() {
  const q = $('cmdInput').value.trim().toLowerCase();
  const files = [...new Set([...state.files.map(base), ...[...state.byDoc.keys()].filter(k => k !== PACKAGE)])].sort();
  const fileItems = files.filter(n => !q || n.toLowerCase().includes(q)).slice(0, 8)
    .map(n => ({ kind: 'file', key: n, html: `${ftype(n)}<span class="t">${esc(n)}</span>${countBadge(state.byDoc.get(n) || [])}` }));
  const findItems = state.data.findings.slice().sort(compare)
    .filter(f => !q || `${f.id} ${f.rule_id} ${f.title}`.toLowerCase().includes(q)).slice(0, 30)
    .map(f => ({ kind: 'finding', key: f.id, html: `<span class="b-${bucket(f)}"><i class="dot"></i></span><span class="rule">${esc(f.rule_id)}</span><span class="t">${esc(f.title)}</span><span class="fid">${esc(f.id)}</span>` }));
  palette.items = [...fileItems, ...findItems];
  palette.index = Math.min(palette.index, Math.max(0, palette.items.length - 1));
  let i = 0;
  const group = (label, items) => items.length
    ? `<div class="cmd-group">${label}</div>` + items.map(it => `<button class="cmd-item ${i === palette.index ? 'on' : ''}" data-i="${i++}" role="option">${it.html}</button>`).join('')
    : '';
  $('cmdList').innerHTML = group('Files', fileItems) + group('Observations', findItems) || '<p class="empty">Nothing matches.</p>';
}

function runPalette(i) {
  const it = palette.items[i];
  if (!it) return;
  closePalette();
  showView('review');
  if (it.kind === 'file') openFile(it.key);
  else {
    if (!state.filtered.some(f => f.id === it.key)) resetFilters(false);
    select(it.key);
  }
}

// ---------------------------------------------------------------------------------------------

function showView(name) {
  document.querySelectorAll('.tab').forEach(v => {
    v.classList.toggle('on', v.dataset.view === name);
    v.setAttribute('aria-selected', String(v.dataset.view === name));
  });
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

function setSide(collapsed) {
  document.body.classList.toggle('side-collapsed', collapsed);
  $('sideExpand').hidden = !collapsed;
  localStorage.setItem('dpr-side', collapsed ? 'collapsed' : 'open');
}

function closeDrawers() { document.body.classList.remove('files-open', 'sug-open'); }

function bind() {
  document.querySelectorAll('.tab').forEach(v => v.addEventListener('click', () => {
    showView(v.dataset.view);
    history.replaceState(null, '', v.dataset.view === 'review' ? `#${state.selectedId || ''}` : `#${v.dataset.view}`);
  }));
  const onFile = e => { const b = e.target.closest('.file'); if (b) openFile(b.dataset.file); };
  $('tree').addEventListener('click', onFile);
  $('sideNav').addEventListener('click', onFile);
  $('sugList').addEventListener('click', e => {
    const card = e.target.closest('.sug');
    if (!card) return;
    const f = state.data.findings.find(x => x.id === card.dataset.id);
    const act = e.target.closest('[data-act]');
    if (act) { decide(f, act.dataset.act); return; }
    const chip = e.target.closest('[data-ev]');
    if (chip) {
      const ev = state.evidence.get(chip.dataset.ev);
      openDoc(docKey(ev), ev.id);
      document.body.classList.remove('sug-open');
      return;
    }
    if (e.target.closest('textarea, details')) return;
    if (card.dataset.id === state.selectedId) {
      if (e.target.closest('[data-toggle]') || e.target.closest('.sug-main')) { state.expanded = !state.expanded; renderList(); }
      return;
    }
    select(card.dataset.id);
  });
  $('sevChips').addEventListener('click', e => {
    const c = e.target.closest('.fpill');
    if (!c) return;
    state.bucket = state.bucket === c.dataset.bucket ? '' : c.dataset.bucket;
    refilter();
    selectFirst();
  });
  $('statusSeg').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    state.status = b.dataset.status;
    document.querySelectorAll('#statusSeg button').forEach(x => x.classList.toggle('on', x === b));
    refilter();
    selectFirst();
  });
  $('searchInput').addEventListener('input', () => { refilter(); selectFirst(); });
  $('prevSug').addEventListener('click', () => step(-1));
  $('nextSug').addEventListener('click', () => step(1));
  $('pagePrev').addEventListener('click', () => goPage(-1));
  $('pageNext').addEventListener('click', () => goPage(1));
  $('zoomIn').addEventListener('click', () => setZoom(1));
  $('zoomOut').addEventListener('click', () => setZoom(-1));
  $('docBody').addEventListener('scroll', updatePageNow, { passive: true });
  $('exportBtn').addEventListener('click', exportCsv);
  $('engineBtn').addEventListener('click', e => {
    e.stopPropagation();
    const open = $('engine').classList.toggle('open');
    $('engineBtn').setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('click', e => { if (!e.target.closest('#engine')) $('engine').classList.remove('open'); });
  $('themeSeg').addEventListener('click', e => { const b = e.target.closest('button'); if (b) applyTheme(b.dataset.theme); });
  darkQuery.addEventListener('change', () => { if (themePref() === 'system') applyTheme('system'); });
  $('sideCollapse').addEventListener('click', () => setSide(true));
  $('sideExpand').addEventListener('click', () => setSide(false));
  $('filesToggle').addEventListener('click', () => { document.body.classList.toggle('files-open'); document.body.classList.remove('sug-open'); });
  $('sugToggle').addEventListener('click', () => { document.body.classList.toggle('sug-open'); document.body.classList.remove('files-open'); });
  $('sugClose').addEventListener('click', closeDrawers);
  $('scrim').addEventListener('click', closeDrawers);
  new MutationObserver(() => {
    $('scrim').hidden = !(narrow() && (document.body.classList.contains('files-open') || document.body.classList.contains('sug-open')));
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  $('cmdInput').addEventListener('input', () => { palette.index = 0; renderPalette(); });
  $('cmdList').addEventListener('click', e => { const b = e.target.closest('.cmd-item'); if (b) runPalette(Number(b.dataset.i)); });
  $('palette').addEventListener('click', e => { if (e.target === $('palette')) closePalette(); });
  $('cmdInput').addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      palette.index = Math.max(0, Math.min(palette.items.length - 1, palette.index + (e.key === 'ArrowDown' ? 1 : -1)));
      renderPalette();
      const on = $('cmdList').querySelector('.cmd-item.on');
      if (on) on.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') { e.preventDefault(); runPalette(palette.index); }
    else if (e.key === 'Escape') closePalette();
  });
  window.addEventListener('hashchange', openFromHash);
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('palette').hidden ? openPalette() : closePalette(); return; }
    if (e.key === 'Escape') { closeDrawers(); $('engine').classList.remove('open'); return; }
    if (e.target.closest('input, textarea, select') || !$('palette').hidden || !$('dialog').hidden || $('view-review').hidden) return;
    const f = state.data.findings.find(x => x.id === state.selectedId);
    if (e.key === '/') { e.preventDefault(); $('searchInput').focus(); }
    else if (['ArrowDown', 'j'].includes(e.key)) { e.preventDefault(); step(1); }
    else if (['ArrowUp', 'k'].includes(e.key)) { e.preventDefault(); step(-1); }
    else if (f && e.key === 'a') decide(f, 'accepted');
    else if (f && e.key === 'r') decide(f, 'rejected');
    else if (f && e.key === 'i') decide(f, 'needs_info');
  });
}

// Deep links: #rules, #package, #<file name>, #<finding id>, #<finding id>:<evidence id>.
function openFromHash() {
  const [target, ev] = decodeURIComponent(location.hash.slice(1)).split(':');
  if (target === 'rules' || target === 'package') { showView(target); selectFirst(); return; }
  showView('review');
  if (target && !target.startsWith('fi-') && (state.byDoc.has(target) || state.files.some(p => base(p) === target))) {
    openFile(target);
    return;
  }
  if (state.data.findings.some(f => f.id === target)) {
    const e = ev && state.evidence.get(ev);
    select(target, e ? { doc: docKey(e), ev: e.id } : {});
  } else selectFirst();
}

function decorate() {
  const labels = { review: ['listChecks', 'Review'], rules: ['shield', 'Rules'], package: ['package', 'Package'] };
  document.querySelectorAll('.tab').forEach(t => {
    const [ic, label] = labels[t.dataset.view];
    t.innerHTML = `${icon(ic)}<span class="lbl">${label}</span>`;
  });
  $('filesToggle').innerHTML = icon('panelLeft');
  $('kbdK').textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
  hydrateIcons();
  applyTheme(themePref());
  if (localStorage.getItem('dpr-side') === 'collapsed') setSide(true);
}

async function main() {
  decorate();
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
    renderTop(); renderEngineMenu(); renderTree(); renderRules(); renderPackage(); bind();
    refilter();
    openFromHash();
    if (new URLSearchParams(location.search).has('engines')) $('engine').classList.add('open');
  } catch (err) {
    $('crumb').textContent = 'Could not load run';
    emptyDoc('Load error', `${err.message}. Start the UI with nhai-review serve --out <run> --package <folder>.`, 'alert');
  }
}

main();
