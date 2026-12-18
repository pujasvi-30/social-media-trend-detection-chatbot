const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];

let allSignals = [];
let allCandidates = [];
let facets = {};
let candidateFacets = {};
let auditData = {};
let chatHistory = [];
let geminiConfigured = false;

const api = async (path, options = {}) => {
  const response = await fetch(path, options);
  const payload = await response.json().catch(() => ({ error: response.statusText }));
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[character]);
const pct = value => `${(Number(value || 0) * 100).toFixed(1)}%`;
const score = value => Number(value || 0).toFixed(3);
const integer = value => Number(value || 0).toLocaleString();
const joined = (items, fallback = 'Not available') => Array.isArray(items) && items.length ? items.join(', ') : fallback;

function go(page) {
  $$('.page,.nav').forEach(element => element.classList.remove('active'));
  $(`#${page}`).classList.add('active');
  $(`.nav[data-page="${page}"]`)?.classList.add('active');
  scrollTo(0, 0);
}

$$('[data-page]').forEach(button => { button.onclick = () => go(button.dataset.page); });
$$('[data-go]').forEach(button => { button.onclick = () => go(button.dataset.go); });

function badgeClass(status) {
  if (String(status).toLowerCase() === 'emerging') return 'emerging';
  if (String(status).toLowerCase() === 'watchlist') return 'review';
  return '';
}

function fillSelect(selector, rows = []) {
  const element = $(selector);
  rows.forEach(row => element.insertAdjacentHTML(
    'beforeend', `<option value="${esc(row.value)}">${esc(row.value)} (${integer(row.count)})</option>`
  ));
}

async function init() {
  const [summary, signalData, facetData, chatStatus, candidateData, candidateFacetData, audit] = await Promise.all([
    api('/api/summary'),
    api('/api/signals?limit=250'),
    api('/api/facets'),
    api('/api/chat/status'),
    api('/api/candidates'),
    api('/api/candidate-facets'),
    api('/api/audit')
  ]);
  allSignals = signalData.signals;
  allCandidates = candidateData.candidates;
  facets = facetData;
  candidateFacets = candidateFacetData;
  auditData = audit;
  geminiConfigured = chatStatus.gemini_configured;

  renderSystemStatus(chatStatus);
  renderDashboard(summary);
  const note = document.createElement('p');
  note.className = 'warning';
  note.textContent = (summary.demo ? 'SYNTHETIC DEMO — not real findings. ' : '') + (summary.methodology_note || '');
  $('#dashboard').prepend(note);

  fillSelect('#topicFilter', facets.topics);
  fillSelect('#languageFilter', facets.languages);
  fillSelect('#stateFilter', facets.states);
  fillSelect('#candidateCategory', candidateFacets.categories);
  fillSelect('#candidateStatus', candidateFacets.statuses);
  fillSelect('#candidateDecision', candidateFacets.decisions);

  if ((candidateData.warnings || []).length) {
    $('#candidateWarning').textContent = candidateData.warnings.join(' ');
    $('#candidateWarning').classList.remove('hidden');
  }
  filterSignals();
  filterCandidates();
  renderAudit();
  chatHome();
}

function renderSystemStatus(status) {
  const systemStatus = $('#systemStatus');
  const geminiStatus = $('#geminiStatus');
  const dataReady = status.candidate_data_loaded ? 'full pipeline' : 'signal package';
  if (status.gemini_configured) {
    systemStatus.innerHTML = `<i></i> ${dataReady} + provider ready`;
    geminiStatus.textContent = `Grounded ${status.provider || 'LLM'} · ${status.model}`;
    $('#llmHelp').textContent = 'The configured LLM receives retrieved evidence only; IDs are checked. Claims still require analyst verification.';
  } else {
    systemStatus.innerHTML = `<i></i> ${dataReady} ready · guided mode`;
    geminiStatus.textContent = 'Guided mode · external LLM chat disabled';
    $('#llmAsk').textContent = 'Ask assistant';
    $('#llmHelp').textContent = 'No API key detected. Free-text questions use the built-in grounded fallback.';
  }
}

function renderDashboard(summary) {
  $('#topPriority').textContent = score(summary.top_priority);
  $('#avgConfidence').textContent = pct(summary.average_confidence);
  $('#evidenceTotal').textContent = integer(summary.evidence_records);
  $('#runDate').textContent = `${integer(summary.surfaced_signals)} high-priority signals · ${integer(summary.evidence_records)} retained posts`;
  $('#kpis').innerHTML = [
    [summary.source_records, 'Source posts screened'],
    [summary.semantic_clusters, 'Semantic clusters'],
    [summary.candidate_episodes, 'Candidate episodes'],
    [summary.surfaced_signals, 'High-priority signals']
  ].map(([value, label]) => `<div class="kpi"><strong>${integer(value)}</strong><span>${label}</span></div>`).join('');

  $('#topSignals').innerHTML = allSignals.map((signal, index) => `
    <div class="signal-row" data-id="${esc(signal.signal_id)}">
      <span class="rank">${index + 1}</span>
      <div><strong>${esc(signal.title)}</strong><small>${esc(signal.review_state)} · ${esc(signal.evidence_tier)}</small></div>
      <span class="score">${score(signal.priority_score)}</span>
    </div>`).join('');

  const funnel = [
    [summary.source_records, 'Source posts screened'],
    [summary.semantic_clusters, 'Semantic clusters'],
    [summary.candidate_episodes, 'Candidate episodes'],
    [summary.candidate_evidence_records, 'Candidate evidence records'],
    [summary.surfaced_signals, 'High-priority signals']
  ];
  $('#funnel').innerHTML = funnel.map(([value, label], index) => `
    <div class="funnel-step" style="width:${100 - index * 10}%"><span>${label}</span><b>${integer(value)}</b></div>`).join('');
  wireSignalLinks();
}

function signalCard(signal) {
  return `<article class="signal-card" data-id="${esc(signal.signal_id)}">
    <div class="card-top">
      <span class="badge ${badgeClass(signal.review_state)}">${esc(signal.review_state)}</span>
      <span class="score">${score(signal.priority_score)}</span>
    </div>
    <h3>${esc(signal.title)}</h3>
    <p>${esc(signal.product)} · ${esc(signal.topic)}<br>${esc(signal.top_platform)} · ${esc(signal.dominant_language)}</p>
    <div class="card-metrics">
      <div><b>${integer(signal.cluster_size)}</b><small>RETAINED POSTS</small></div>
      <div><b>${integer(signal.source_count)}</b><small>SOURCES</small></div>
      <div><b>${pct(signal.confidence_score)}</b><small>CONFIDENCE</small></div>
    </div>
  </article>`;
}

function wireSignalLinks() {
  $$('[data-id]').forEach(card => { card.onclick = () => openSignalDetail(card.dataset.id); });
  $$('[data-chat-signal]').forEach(link => {
    link.onclick = event => { event.preventDefault(); openSignalDetail(link.dataset.chatSignal); };
  });
}

function filterSignals() {
  let rows = [...allSignals];
  const query = $('#search').value.toLowerCase();
  const topic = $('#topicFilter').value;
  const language = $('#languageFilter').value;
  const state = $('#stateFilter').value;
  const sortBy = $('#sortFilter').value;
  rows = rows.filter(signal =>
    (!query || JSON.stringify(signal).toLowerCase().includes(query)) &&
    (!topic || signal.topic === topic) &&
    (!language || signal.dominant_language === language) &&
    (!state || signal.review_state === state)
  );
  rows.sort((first, second) => {
    if (sortBy === 'recent') return String(second.last_post_date).localeCompare(String(first.last_post_date));
    if (sortBy === 'growth') return second.growth_ratio - first.growth_ratio;
    if (sortBy === 'relevance') return second.confidence_score - first.confidence_score;
    return second.priority_score - first.priority_score;
  });
  $('#resultsCount').textContent = `Showing ${rows.length} of ${allSignals.length} high-priority surfaced signals`;
  $('#signalGrid').innerHTML = rows.map(signalCard).join('') || '<div class="panel">No matching signals.</div>';
  wireSignalLinks();
}

['#search', '#topicFilter', '#languageFilter', '#stateFilter', '#sortFilter'].forEach(selector => {
  $(selector).addEventListener(selector === '#search' ? 'input' : 'change', filterSignals);
});

function candidateCard(candidate) {
  const promoted = candidate.decision_state === 'Contributed to surfaced signal';
  return `<article class="signal-card candidate-card" data-episode-id="${esc(candidate.episode_id)}">
    <div class="card-top">
      <span class="badge ${badgeClass(candidate.status)}">${esc(candidate.status)}</span>
      <span class="score">${score(candidate.priority_score)}</span>
    </div>
    <span class="decision ${promoted ? 'promoted' : 'queue'}">${esc(candidate.decision_state)}</span>
    <h3>${esc(candidate.title)}</h3>
    <p>${esc(candidate.episode_id)} · ${esc(joined(candidate.brands, 'Unspecified product'))}<br>${esc(candidate.topic)} · ${esc(candidate.start_date)} to ${esc(candidate.end_date)}</p>
    <div class="card-metrics">
      <div><b>${integer(candidate.post_count)}</b><small>EPISODE POSTS</small></div>
      <div><b>${integer(candidate.source_count)}</b><small>SOURCES</small></div>
      <div><b>${Number(candidate.growth_ratio).toFixed(1)}×</b><small>VS BASELINE</small></div>
    </div>
  </article>`;
}

function wireCandidateLinks() {
  $$('[data-episode-id]').forEach(card => {
    card.onclick = () => openCandidateDetail(card.dataset.episodeId);
  });
  $$('[data-chat-episode]').forEach(link => {
    link.onclick = event => { event.preventDefault(); openCandidateDetail(link.dataset.chatEpisode); };
  });
}

function filterCandidates() {
  let rows = [...allCandidates];
  const query = $('#candidateSearch').value.toLowerCase();
  const category = $('#candidateCategory').value;
  const status = $('#candidateStatus').value;
  const decision = $('#candidateDecision').value;
  const sortBy = $('#candidateSort').value;
  rows = rows.filter(candidate =>
    (!query || JSON.stringify(candidate).toLowerCase().includes(query)) &&
    (!category || candidate.category === category) &&
    (!status || candidate.status === status) &&
    (!decision || candidate.decision_state === decision)
  );
  rows.sort((first, second) => {
    if (sortBy === 'recent') return String(second.end_date).localeCompare(String(first.end_date));
    if (sortBy === 'growth') return second.growth_ratio - first.growth_ratio;
    if (sortBy === 'confidence') return second.confidence_score - first.confidence_score;
    return second.priority_score - first.priority_score;
  });
  $('#candidateResultsCount').textContent = `Showing ${rows.length} of ${allCandidates.length} candidate episodes`;
  $('#candidateGrid').innerHTML = rows.map(candidateCard).join('') || '<div class="panel">No matching candidate episodes.</div>';
  wireCandidateLinks();
}

['#candidateSearch', '#candidateCategory', '#candidateStatus', '#candidateDecision', '#candidateSort'].forEach(selector => {
  $(selector).addEventListener(selector === '#candidateSearch' ? 'input' : 'change', filterCandidates);
});

function reviewForm(item) {
  return `<div class="review-form">
    <h3>Human verification</h3>
    <select id="reviewStatus"><option value="">Choose decision…</option><option>Confirmed signal</option><option>Watch</option><option>Not a signal</option></select>
    <input id="reviewLabel" placeholder="Human-readable label" value="${esc(item.review?.label || '')}">
    <textarea id="reviewNotes" placeholder="Add corroboration, false-positive reason, or next action.">${esc(item.review?.notes || '')}</textarea>
    <button class="primary" id="saveReview">Save review</button> <span id="reviewSaved" class="saved">${item.review ? `Saved: ${esc(item.review.status)}` : ''}</span>
  </div>`;
}

async function openSignalDetail(id) {
  const signal = await api(`/api/signals/${encodeURIComponent(id)}`);
  const maximum = Math.max(...signal.trend.map(point => point.count), 1);
  const interpretation = signal.interpretation || {};
  const timeline = signal.timeline || {};
  $('#detailContent').innerHTML = `<div class="detail">
    <p class="eyebrow">SURFACED SIGNAL · ${esc(signal.signal_id)} · ${esc(signal.review_state)} · ${esc(signal.evidence_tier)}</p>
    <h2>${esc(signal.title)}</h2>
    <p class="detail-meta">${esc(signal.product)} · ${esc(signal.topic)} · ${esc(timeline.first_post_date)} to ${esc(timeline.last_post_date)}</p>
    <div class="detail-scores">
      <div><b>${score(signal.priority_score)}</b><small>PRIORITY</small></div>
      <div><b>${score(signal.emergence_score)}</b><small>EMERGENCE</small></div>
      <div><b>${score(signal.confidence_score)}</b><small>CONFIDENCE</small></div>
      <div><b>${score(signal.impact_score)}</b><small>IMPACT</small></div>
      <div><b>${integer(signal.cluster_size)}</b><small>RETAINED POSTS</small></div>
    </div>
    <div class="interpretation-grid">
      <section><h3>Evidence summary</h3><p>${esc(interpretation.evidence_summary || signal.summary)}</p></section>
      <section><h3>Why it was flagged</h3><p>${esc(interpretation.why_flagged || 'Prioritized by the deterministic signal-scoring pipeline.')}</p></section>
      <section><h3>Limitations</h3><p>${esc(interpretation.limitations || signal.limitations)}</p></section>
      <section><h3>Suggested analyst action</h3><p>${esc(interpretation.suggested_analyst_action || signal.analyst_action)}</p></section>
    </div>
    <h3>Evidence timeline</h3>
    <div class="trend">${signal.trend.map(point => `<div class="bar" title="${esc(point.week)}: ${integer(point.count)}" style="height:${Math.max(3, point.count / maximum * 100)}%"></div>`).join('')}</div>
    <h3>Retained grounding evidence</h3>
    ${signal.evidence.map(item => `<div class="evidence ${item.representative ? 'representative' : ''}">
      <small>${esc(item.record_id)} · ${esc(item.date)} · ${esc(item['Site Name'])} · ${esc(item.language)}${item.representative ? ' · REPRESENTATIVE' : ''}</small>
      <p>${esc(item.text)}</p>${item.fit_reason ? `<span>${esc(item.fit_reason)}</span>` : ''}
    </div>`).join('')}
    ${reviewForm(signal)}
    <div class="warning">Surfaced means prioritized for review—not clinically or regulatorily validated.</div>
  </div>`;
  prepareReview(signal.signal_id, signal.review);
  $('#detailModal').showModal();
}

async function openCandidateDetail(id) {
  const candidate = await api(`/api/candidates/${encodeURIComponent(id)}`);
  const promoted = candidate.decision_state === 'Contributed to surfaced signal';
  const linkedSignals = candidate.linked_signal_ids.map(signalId => `<a href="#" data-chat-signal="${esc(signalId)}">${esc(signalId)}</a>`).join(', ');
  $('#detailContent').innerHTML = `<div class="detail">
    <p class="eyebrow">CANDIDATE EPISODE · ${esc(candidate.episode_id)} · ${esc(candidate.status)}</p>
    <h2>${esc(candidate.title)}</h2>
    <p class="detail-meta">${esc(candidate.cluster_id)} · ${esc(joined(candidate.brands, 'Unspecified product'))} · ${esc(candidate.topic)} · ${esc(candidate.start_date)} to ${esc(candidate.end_date)}</p>
    <div class="detail-scores">
      <div><b>${score(candidate.priority_score)}</b><small>PRIORITY</small></div>
      <div><b>${score(candidate.emergence_score)}</b><small>EMERGENCE</small></div>
      <div><b>${score(candidate.confidence_score)}</b><small>CONFIDENCE</small></div>
      <div><b>${score(candidate.impact_score)}</b><small>IMPACT</small></div>
      <div><b>${integer(candidate.post_count)}</b><small>EPISODE POSTS</small></div>
    </div>
    <div class="candidate-decision ${promoted ? 'promoted' : 'queue'}"><b>${esc(candidate.decision_state)}</b>${linkedSignals ? `<span>Linked surfaced signal: ${linkedSignals}</span>` : '<span>Available for analyst review; not promoted by automated curation.</span>'}</div>
    <div class="interpretation-grid">
      <section><h3>Recent versus baseline</h3><p>${integer(candidate.recent_post_count)} recent posts versus ${integer(candidate.baseline_post_count)} baseline posts; smoothed ratio ${Number(candidate.growth_ratio).toFixed(2)}×.</p></section>
      <section><h3>Evidence independence</h3><p>${integer(candidate.source_count)} sources across ${integer(candidate.active_days)} active days and ${integer(candidate.language_count)} language(s).</p></section>
      <section><h3>Keywords</h3><p>${esc(joined(candidate.top_keywords))}</p></section>
      <section><h3>Low-engagement evidence</h3><p>${pct(candidate.low_engagement_fraction)} of posts with known engagement were low-engagement.</p></section>
    </div>
    <h3>Complete candidate evidence</h3>
    ${candidate.evidence.map(item => `<div class="evidence ${item.representative ? 'representative' : ''}">
      <div class="evidence-state ${item.retained_in_final ? 'retained' : 'excluded'}">${item.retained_in_final ? 'Retained in surfaced signal' : 'Not retained in surfaced signal'}</div>
      <small>${esc(item.record_id)} · ${esc(item.date)} · ${esc(item.source)} · ${esc(item.language)}</small>
      <p>${esc(item.summary || item.content)}</p>
      ${item.classification_reason ? `<span>${esc(item.classification_reason)}</span>` : ''}
      ${item.exclusion_reasons.length ? `<div class="exclusion-reason"><b>Curation reason:</b> ${esc(item.exclusion_reasons.join('; '))}</div>` : ''}
    </div>`).join('')}
    ${reviewForm(candidate)}
    <div class="warning">Candidate episodes meet scoring thresholds but may be mixed, duplicated or weakly corroborated. Analyst review is required.</div>
  </div>`;
  prepareReview(candidate.episode_id, candidate.review);
  wireSignalLinks();
  $('#detailModal').showModal();
}

function prepareReview(itemId, review) {
  if (review) $('#reviewStatus').value = review.status;
  $('#saveReview').onclick = () => saveReview(itemId);
}

async function saveReview(itemId) {
  const status = $('#reviewStatus').value;
  if (!status) {
    $('#reviewSaved').textContent = 'Choose a decision first.';
    return;
  }
  try {
    const data = await api('/api/reviews', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ signal_id: itemId, status, label: $('#reviewLabel').value, notes: $('#reviewNotes').value })
    });
    $('#reviewSaved').textContent = `Saved: ${data.review.status}`;
    const row = allSignals.find(item => item.signal_id === itemId) || allCandidates.find(item => item.episode_id === itemId);
    if (row) row.review = data.review;
  } catch (error) {
    $('#reviewSaved').textContent = error.message;
  }
}

$('#closeModal').onclick = () => $('#detailModal').close();
$('#detailModal').addEventListener('click', event => {
  if (event.target === $('#detailModal')) $('#detailModal').close();
});

function renderAudit() {
  $('#auditKpis').innerHTML = [
    [auditData.clusters, 'Semantic clusters'],
    [auditData.candidate_episodes, 'Candidate episodes'],
    [auditData.candidate_evidence_records, 'Candidate evidence'],
    [auditData.curation_exclusions, 'Curation exclusions']
  ].map(([value, label]) => `<div class="kpi"><strong>${integer(value)}</strong><span>${label}</span></div>`).join('');
  filterClusters();
  filterExclusions();
}

function filterClusters() {
  const query = $('#clusterSearch').value.toLowerCase();
  const rows = (auditData.top_clusters || []).filter(row => !query || JSON.stringify(row).toLowerCase().includes(query));
  $('#clusterTable').innerHTML = `<div class="table-summary">${integer(rows.length)} of ${integer((auditData.top_clusters || []).length)} clusters</div>${rows.map(row => `<div class="table-row"><div><b>${esc(row.cluster_id)}</b><span>${esc(row.topic)}</span></div><strong>${integer(row.post_count)}</strong><small>${esc(joined(row.brands, 'No focal brand'))}<br>${esc(joined(row.keywords, 'No keywords'))}</small></div>`).join('') || '<p>No matching clusters.</p>'}`;
}

function filterExclusions() {
  const query = $('#exclusionSearch').value.toLowerCase();
  const rows = (auditData.exclusions || []).filter(row => !query || JSON.stringify(row).toLowerCase().includes(query));
  $('#exclusionTable').innerHTML = `<div class="table-summary">${integer(rows.length)} of ${integer((auditData.exclusions || []).length)} excluded records</div>${rows.map(row => `<div class="table-row exclusion-row"><div><b>${esc(row.record_id)}</b><span>${esc(row.date)} · ${esc(row.source)} · ${esc(row.brand || 'No focal brand')}</span></div><small>${esc(row.reason)}<br>${esc(row.summary)}</small></div>`).join('') || '<p>No matching exclusions.</p>'}`;
}

$('#clusterSearch').addEventListener('input', filterClusters);
$('#exclusionSearch').addEventListener('input', filterExclusions);

const menu = {
  home: {
    text: 'I can guide you through both the surfaced candidate layer and the complete candidate review queue. What would you like to inspect?',
    options: [['High-priority signals', 'priority'], ['All candidate episodes', 'allcandidates'], ['Emerging candidates', 'emergingcandidates'], ['Watchlist candidates', 'watchlistcandidates'], ['Availability candidates', 'accesscandidates'], ['Scoring method', 'method']]
  },
  method: {
    text: 'Clusters are discovery groups. Candidate episodes pass deterministic temporal scoring. Surfaced signals remain algorithmic until reviewed. Only an analyst can mark a result validated.',
    options: [['Open Method page', 'openmethod'], ['Open audit', 'openaudit'], ['Back to menu', 'home']]
  }
};

function scrollChat() {
  const messages = $('#chatMessages');
  messages.scrollTop = messages.scrollHeight;
}

function setChatOptions(options) {
  $('#chatOptions').innerHTML = options.map(([label, target]) => `<button data-chat="${esc(target)}">${esc(label)}</button>`).join('');
  $$('[data-chat]').forEach(button => { button.onclick = () => chatAction(button.dataset.chat, button.textContent); });
}

function chatHome() {
  chatHistory = [];
  $('#chatMessages').innerHTML = '';
  renderChat('home');
}

function renderChat(key) {
  const node = menu[key] || menu.home;
  chatHistory.push(key);
  $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message">${esc(node.text)}</div>`);
  setChatOptions(node.options);
  scrollChat();
}

function showSignalList(rows) {
  const top = rows.slice(0, 6);
  $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message">${top.length ? 'High-priority evidence-linked signals:' : 'No surfaced signals match that path.'}<br><br>${top.map((signal, index) => `<a href="#" data-chat-signal="${esc(signal.signal_id)}">${index + 1}. ${esc(signal.title)} — priority ${score(signal.priority_score)}</a>`).join('<br>')}</div>`);
  setChatOptions([['Explore another path', 'home']]);
  wireSignalLinks();
  scrollChat();
}

function showCandidateList(rows) {
  const top = rows.slice(0, 14);
  $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message">${top.length ? 'Candidate episodes available for review:' : 'No candidates match that path.'}<br><br>${top.map((candidate, index) => `<a href="#" data-chat-episode="${esc(candidate.episode_id)}">${index + 1}. ${esc(candidate.title)} — ${esc(candidate.status)}, priority ${score(candidate.priority_score)}</a>`).join('<br>')}</div>`);
  setChatOptions([['Open candidate queue', 'opencandidates'], ['Explore another path', 'home']]);
  wireCandidateLinks();
  scrollChat();
}

function chatAction(target, label) {
  if (target.startsWith('ask:')) {
    askGemini(target.slice(4));
    return;
  }
  $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message user">${esc(label)}</div>`);
  if (target === 'openmethod') { go('method'); return; }
  if (target === 'openaudit') { go('audit'); return; }
  if (target === 'opencandidates') { go('candidates'); return; }
  if (menu[target]) { renderChat(target); return; }
  if (target === 'priority') { showSignalList([...allSignals].sort((a, b) => b.priority_score - a.priority_score)); return; }
  let rows = [...allCandidates];
  if (target === 'emergingcandidates') rows = rows.filter(item => item.status === 'emerging');
  if (target === 'watchlistcandidates') rows = rows.filter(item => item.status === 'watchlist');
  if (target === 'accesscandidates') rows = rows.filter(item => item.category === 'availability');
  rows.sort((a, b) => b.priority_score - a.priority_score);
  showCandidateList(rows);
}

async function askGemini(question) {
  const input = $('#llmInput');
  const button = $('#llmAsk');
  const cleanQuestion = String(question || '').trim();
  if (!cleanQuestion) return;
  $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message user">${esc(cleanQuestion)}</div>`);
  input.value = '';
  input.disabled = true;
  button.disabled = true;
  button.textContent = 'Thinking…';
  const loading = document.createElement('div');
  loading.className = 'message loading';
  loading.textContent = 'Searching surfaced signals and candidate evidence…';
  $('#chatMessages').appendChild(loading);
  scrollChat();
  try {
    const response = await api('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: cleanQuestion })
    });
    loading.remove();
    const signals = (response.cited_signal_ids || []).map(id => `<a href="#" data-chat-signal="${esc(id)}">${esc(id)}</a>`).join(', ');
    const episodes = (response.cited_episode_ids || []).map(id => `<a href="#" data-chat-episode="${esc(id)}">${esc(id)}</a>`).join(', ');
    const records = (response.cited_record_ids || []).map(esc).join(', ');
    const citations = [signals ? `<b>Signals:</b> ${signals}` : '', episodes ? `<b>Candidate episodes:</b> ${episodes}` : '', records ? `<b>Records:</b> ${records}` : ''].filter(Boolean).join('<br>');
    $('#chatMessages').insertAdjacentHTML('beforeend', `<div class="message assistant"><div>${esc(response.answer).replace(/\n/g, '<br>')}</div>${citations ? `<div class="citations">${citations}</div>` : ''}${response.limitations ? `<div class="limitations"><b>Limitations:</b> ${esc(response.limitations)}</div>` : ''}<small class="answer-mode">${esc(response.mode === 'gemini_grounded' ? 'Grounded LLM answer' : response.mode.replaceAll('_', ' '))}</small></div>`);
    wireSignalLinks();
    wireCandidateLinks();
    const followUps = (response.follow_up_options || []).map(option => [option, `ask:${option}`]);
    setChatOptions(followUps.length ? followUps : [['Return to guided menu', 'home']]);
  } catch (error) {
    loading.textContent = `The question could not be answered: ${error.message}`;
    loading.classList.remove('loading');
    setChatOptions([['Return to guided menu', 'home']]);
  } finally {
    input.disabled = false;
    button.disabled = false;
    button.textContent = 'Ask assistant';
    input.focus();
    scrollChat();
  }
}

$('#homeChat').onclick = chatHome;
$('#backChat').onclick = () => {
  if (chatHistory.length > 1) {
    chatHistory.pop();
    $('#chatMessages').innerHTML = '';
    const previous = chatHistory.pop();
    renderChat(previous);
  } else chatHome();
};
$('#llmForm').addEventListener('submit', event => {
  event.preventDefault();
  askGemini($('#llmInput').value);
});

init().catch(error => {
  document.body.innerHTML = `<main><div class="panel startup-error"><h1>Could not load MedAlert</h1><p>${esc(error.message)}</p><p>Keep the app inside <code>medalert_pipeline</code>, or set <code>MEDALERT_KNOWLEDGE_PATH</code> and <code>MEDALERT_PIPELINE_DATA</code>, then restart.</p></div></main>`;
});
