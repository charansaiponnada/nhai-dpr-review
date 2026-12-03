const state = {
  data: null,
  evidence: new Map(),
  filtered: [],
  selectedId: null,
};

const els = {
  packageName: document.getElementById('packageName'),
  generatedAt: document.getElementById('generatedAt'),
  stats: document.getElementById('stats'),
  ruleSummaryBody: document.getElementById('ruleSummaryBody'),
  findingsList: document.getElementById('findingsList'),
  detail: document.getElementById('detail'),
  searchInput: document.getElementById('searchInput'),
  verdictFilter: document.getElementById('verdictFilter'),
  severityFilter: document.getElementById('severityFilter'),
  ruleFilter: document.getElementById('ruleFilter'),
  resetBtn: document.getElementById('resetBtn'),
  resultCount: document.getElementById('resultCount'),
  filesList: document.getElementById('filesList'),
  extractionList: document.getElementById('extractionList'),
  skippedList: document.getElementById('skippedList'),
  tpl: document.getElementById('findingCardTpl'),
};

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function fmtVerdict(v) { return v === 'MANUAL_CHECK' ? 'MANUAL CHECK' : v; }
function sevClass(s) { return s ? s.toLowerCase() : 'none'; }
function shortText(s, n=160) { const t = String(s || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n-1) + '…' : t; }

function buildEvidenceMap(data) {
  state.evidence.clear();
  for (const ev of data.evidence || []) state.evidence.set(ev.id, ev);
}

function countBy(items, keyFn) {
  const m = new Map();
  for (const it of items) { const k = keyFn(it); m.set(k, (m.get(k) || 0) + 1); }
  return m;
}

function renderStats() {
  const findings = state.data.findings || [];
  const verdicts = countBy(findings, f => f.verdict);
  const sevs = countBy(findings.filter(f => f.verdict === 'FAIL'), f => f.severity || 'none');
  const cards = [
    ['Findings', findings.length, 'all rule outcomes except PASS rows in list'],
    ['FAIL', verdicts.get('FAIL') || 0, 'needs review/fix'],
    ['ALERT', verdicts.get('ALERT') || 0, 'could not be fully checked'],
    ['MANUAL', verdicts.get('MANUAL_CHECK') || 0, 'officer judgement'],
    ['Critical/Major', (sevs.get('critical')||0) + (sevs.get('major')||0), 'highest impact FAILs'],
    ['Minor/Advisory', (sevs.get('minor')||0) + (sevs.get('advisory')||0), 'lower impact FAILs'],
  ];
  els.stats.innerHTML = cards.map(([label,value,hint]) => `
    <div class="stat"><div class="label">${esc(label)}</div><div class="value">${value}</div><div class="hint">${esc(hint)}</div></div>
  `).join('');
}

function renderRuleSummary() {
  const rows = state.data.rule_summaries || [];
  els.ruleSummaryBody.innerHTML = rows.map(r => `
    <tr>
      <td><strong>${esc(r.rule_id)}</strong><div style="color:#5d676d;font-size:12px;white-space:normal">${esc(r.title||'')}</div></td>
      <td>${r.checked}</td><td>${r.passed}</td><td>${r.failed}</td><td>${r.alerts}</td><td>${r.manual_checks}</td><td>${r.not_applicable}</td>
    </tr>
  `).join('');
}

function fillFilters() {
  const findings = state.data.findings || [];
  for (const v of [...new Set(findings.map(f=>f.verdict))].sort()) {
    const o=document.createElement('option'); o.value=v; o.textContent=fmtVerdict(v); els.verdictFilter.appendChild(o);
  }
  for (const v of [...new Set(findings.map(f=>f.severity).filter(Boolean))].sort()) {
    const o=document.createElement('option'); o.value=v; o.textContent=v; els.severityFilter.appendChild(o);
  }
  for (const v of [...new Set(findings.map(f=>f.rule_id))].sort()) {
    const o=document.createElement('option'); o.value=v; o.textContent=v; els.ruleFilter.appendChild(o);
  }
}

function findingMatches(f) {
  const q = els.searchInput.value.trim().toLowerCase();
  if (els.verdictFilter.value && f.verdict !== els.verdictFilter.value) return false;
  if (els.severityFilter.value && (f.severity || '') !== els.severityFilter.value) return false;
  if (els.ruleFilter.value && f.rule_id !== els.ruleFilter.value) return false;
  if (!q) return true;
  const evText = (f.evidence||[]).map(r => {
    const e = state.evidence.get(r.evidence_id);
    return e ? [e.locator?.document,e.locator?.sheet,e.locator?.cell,e.text,e.locator?.page].join(' ') : '';
  }).join(' ');
  const hay = [f.rule_id,f.verdict,f.severity,f.title,f.detail,f.suggested_action,evText].join(' ').toLowerCase();
  return hay.includes(q);
}

function renderFindings() {
  state.filtered = (state.data.findings || []).filter(findingMatches);
  els.resultCount.textContent = `${state.filtered.length} finding(s) shown`;
  if (!state.filtered.length) {
    els.findingsList.innerHTML = `<div class="empty-state">No findings match the current filters.</div>`;
    renderDetail(null);
    return;
  }
  if (!state.filtered.some(f => f.id === state.selectedId)) state.selectedId = state.filtered[0].id;
  els.findingsList.innerHTML = '';
  for (const f of state.filtered) {
    const node = els.tpl.content.firstElementChild.cloneNode(true);
    node.dataset.id = f.id;
    node.classList.toggle('active', f.id === state.selectedId);
    node.querySelector('.pill.rule').textContent = f.rule_id;
    const v = node.querySelector('.pill.verdict'); v.textContent = fmtVerdict(f.verdict); v.classList.add(f.verdict);
    const s = node.querySelector('.pill.severity'); s.textContent = f.severity || ''; s.classList.add(sevClass(f.severity));
    node.querySelector('.finding-title').textContent = f.title;
    node.querySelector('.finding-detail').textContent = shortText(f.detail || f.suggested_action || '', 180);
    const firstEv = (f.evidence||[]).map(r=>state.evidence.get(r.evidence_id)).find(Boolean);
    node.querySelector('.finding-foot').textContent = firstEv ? `Evidence: ${locatorText(firstEv.locator)}` : 'No evidence ref';
    node.addEventListener('click', () => { state.selectedId = f.id; renderFindings(); renderDetail(f); });
    els.findingsList.appendChild(node);
  }
  renderDetail(state.filtered.find(f => f.id === state.selectedId) || null);
}

function locatorText(loc) {
  if (!loc) return '';
  if (loc.kind === 'pdf') return `${loc.document} p.${loc.page}${loc.bbox ? ' [bbox]' : ''}`;
  if (loc.kind === 'xlsx') return `${loc.document} [${loc.sheet}]!${loc.cell || ''}`;
  if (loc.kind === 'pptx') return `${loc.document} slide ${loc.slide}`;
  return loc.document || loc.kind || '';
}

function renderDetail(f) {
  if (!f) { els.detail.className = 'detail empty'; els.detail.textContent = 'Select a finding to inspect evidence.'; return; }
  els.detail.className = 'detail';
  const evidence = (f.evidence || []).map(ref => {
    const ev = state.evidence.get(ref.evidence_id);
    if (!ev) return `<div class="evidence"><div class="role">${esc(ref.role)}</div><div class="loc">Missing evidence ${esc(ref.evidence_id)}</div></div>`;
    return `<div class="evidence">
      <div class="role">${esc(ref.role)} · ${esc(ref.evidence_id)}</div>
      <div class="loc">${esc(locatorText(ev.locator))}</div>
      <div class="text">${esc(ev.text || '')}</div>
      <div class="method">method: ${esc(ev.method)} · confidence: ${esc(ev.confidence)}${ev.locator?.bbox ? ` · bbox: ${esc(JSON.stringify(ev.locator.bbox))}` : ''}</div>
    </div>`;
  }).join('');
  els.detail.innerHTML = `
    <h3>${esc(f.title)}</h3>
    <div class="meta">
      <span class="pill rule">${esc(f.rule_id)}</span>
      <span class="pill verdict ${esc(f.verdict)}">${esc(fmtVerdict(f.verdict))}</span>
      ${f.severity ? `<span class="pill severity ${esc(sevClass(f.severity))}">${esc(f.severity)}</span>` : ''}
      <span class="pill rule">${esc(f.status || 'draft')}</span>
      <span class="pill rule">${f.machine_generated ? 'machine-generated' : 'manual'}</span>
    </div>
    <div class="block"><h4>Detail</h4><p>${esc(f.detail || '—')}</p></div>
    <div class="block"><h4>Suggested Action</h4><p>${esc(f.suggested_action || '—')}</p></div>
    <div class="block"><h4>Evidence</h4><div class="evidence-list">${evidence || '<p>—</p>'}</div></div>
  `;
}

function renderManifest() {
  const m = state.data.manifest || {};
  els.packageName.textContent = m.package || 'Package';
  els.generatedAt.textContent = m.generated_at ? `Generated ${m.generated_at}` : '';
  els.filesList.innerHTML = (m.files || []).map(f => `<div class="simple-item"><div class="k">${esc(f.name)}</div><div class="v">${esc(f.bytes)} bytes · sha256 ${esc((f.sha256||'').slice(0,16))}…</div></div>`).join('') || '<div class="simple-item">No files</div>';
  const extraction = m.extraction || {};
  els.extractionList.innerHTML = Object.keys(extraction).sort().map(k => {
    const v = extraction[k]; const detail = Object.entries(v).map(([kk,vv])=>`${kk}: ${vv}`).join(' · ');
    return `<div class="simple-item"><div class="k">${esc(k)}</div><div class="v">${esc(detail)}</div></div>`;
  }).join('') || '<div class="simple-item">No extraction stats</div>';
  const skipped = m.skipped_files || [];
  els.skippedList.innerHTML = skipped.length ? skipped.map(s=>`<div class="simple-item"><div class="k">${esc(s)}</div><div class="v">Not handled by current pipeline</div></div>`).join('') : '<div class="simple-item">None</div>';
}

function bind() {
  for (const el of [els.searchInput, els.verdictFilter, els.severityFilter, els.ruleFilter]) el.addEventListener('input', renderFindings);
  els.resetBtn.addEventListener('click', () => {
    els.searchInput.value = ''; els.verdictFilter.value = ''; els.severityFilter.value = ''; els.ruleFilter.value = ''; renderFindings();
  });
}

async function main() {
  try {
    const res = await fetch('/api/run', { cache: 'no-store' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Failed to load run');
    state.data = data;
    buildEvidenceMap(data);
    renderStats();
    renderRuleSummary();
    fillFilters();
    renderManifest();
    bind();
    renderFindings();
  } catch (err) {
    els.packageName.textContent = 'Could not load run';
    els.detail.className = 'detail';
    els.detail.innerHTML = `<h3>Load error</h3><p>${esc(err.message)}</p><p>Run <code>nhai-review serve --out out</code> in the output directory, or open this UI through that server.</p>`;
  }
}
main();
