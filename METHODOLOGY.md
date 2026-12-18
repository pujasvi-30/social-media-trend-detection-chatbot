# Portable v1 methodology and implementation boundaries

This is a new, explicit baseline—not the missing original final scoring code.
The original 55/25/20 top-level weights are retained, but the components below
were implemented in this version. Do not present them as mentor-approved or
empirically calibrated. Zero candidates is a valid output.

## Generalization contract

Text is mandatory for analysis. Dates are mandatory for temporal detection;
undated posts are retained locally and excluded from scored episodes. Platforms
and engagement are optional, but missing values reduce available evidence rather
than being invented. Language metadata is optional: the classifier interprets
original multilingual text and the embedding model encodes original text locally.
English summaries are display aids, not the source evidence.

Record IDs derive from file-byte hash and row index. They are stable for the same
input file; a re-export, edited file or appended dataset is a new dataset/run.
Original IDs are preserved locally. Unicode/whitespace/case-normalized exact text
duplicates are collapsed with a canonical-record map. This can also collapse
independently authored identical text, so audit that map. No semantic/near-duplicate
deletion is performed. Sarcasm, spelling variations and domain shifts still require
evaluation. Text beyond max_text_chars is retained and excluded with a reason,
not silently truncated before classification.

Scope/router rules are opt-in literal substring gates; they do not understand
negation or translation. Empty defaults retain all usable text. Validate recall
before using them to reduce API costs. LLM candidate labels do not establish trends.

## Clustering and episodes

Multilingual sentence-transformer embeddings are normalized; sklearn HDBSCAN
runs separately inside the first returned category and case-folded product name.
All category labels are retained in classifications.json; only the first is used
for clustering. Product aliases are not resolved through a drug ontology, and
multi-product reports currently receive one focal product. These choices can
fragment related discussions. Evaluate and extend them for company deployment.

UMAP is intentionally omitted to reduce dependencies and stochastic distortion
for small groups; the original clustering counts will not be reproduced.
Small groups and HDBSCAN noise remain in the exclusions audit. Consecutive posts
more than episode_gap_days apart split into separate temporal episodes.

Demo mode uses character TF-IDF and fixed synthetic labels, not the real LLM or
semantic embedding model. It is restricted to the shipped synthetic fixture.

## Scoring (all components 0–1)

Windows end at the latest dated, router-selected post, not the computer clock.
Defaults: recent 14 days, preceding baseline 28 days. Recent count r is within
the episode; baseline b is from the corresponding full semantic cluster.

- Smoothed rate ratio = ((r + 0.5) / recent_days) / ((b + 0.5) / baseline_days).
- Growth = clamp((ratio - 1) / 4, 0, 1).
- Novelty = 1 / (1 + b).
- Volume = min(r / 5, 1).
- Low engagement = fraction of recent posts with known engagement <= 2;
  contributes zero when no engagement is known. This is absence of supporting
  evidence, not a claim that unknown engagement is high.
- Emergence = 0.35 growth + 0.25 novelty + 0.20 volume + 0.20 low engagement.
- Confidence = 0.40 volume + 0.30 min(recent known platforms / 3, 1)
  + 0.30 min(recent active calendar days / 3, 1).
- Impact = configurable category weight, default 0.5; not an LLM medical-severity judgment.
- Priority = 0.55 emergence + 0.25 confidence + 0.20 impact.

Emerging additionally requires the configured priority threshold, at least three
recent posts, two known platforms and two active days by default. It also requires
the dated input span to reach the beginning of the baseline window. A sufficient
span is necessary but not proof of complete sampling; analysts must verify
coverage. Otherwise an active episode is watchlist. Episodes without recent posts
remain historical exclusions. Confidence is a support heuristic, not a calibrated
probability; platforms are not proof of independent authors.

## Required before calling this company-ready

1. Compare predictions with a human-labelled, stratified holdout spanning languages,
   platforms, drugs and negative examples. Measure routing recall, per-category
   precision/recall/F1, cluster coherence, top-k precision and false-negative review.
2. Calibrate time windows, HDBSCAN settings and score cutoffs on development data;
   evaluate once on separate holdout data. Never tune to force a desired signal count.
3. Test another drug class and an unfamiliar export format. Confirm mappings,
   product aliases, category fit, date coverage and unknown fields.
4. Record actual wall time, API counts/tokens, retry delays and analyst-review time.
   The meeting's 6–8-week manual estimate is a stakeholder estimate, not a measured
   experimental baseline. Do not claim a percentage saving without comparable work.
5. Add organisation-approved provider configuration and data-processing review.
   Removing names or brand names alone does not establish compliance.
6. For shared deployment add authentication, authorization, secret management,
   tenant isolation, durable background jobs, full database schema, append-only
   review events, retention/deletion policy, backups and monitoring.

## Transparent timing estimate

If U uncached posts remain, B posts per batch and Q requests per minute, the
quota-limited batching estimate is ceil(U/B)/Q minutes, excluding model latency,
retry delays, embedding download, computation and analyst review. Use measured
batch latency as well: approximate processing >= max(batch_count/Q minutes,
batch_count * measured_batch_seconds / 60). Provider token limits may dominate.
Set account-level spending limits separately. Local run.json records invocation
elapsed time; api_audit.jsonl preserves successful batch latencies across resumes.

## Grounded chat limits

The selected provider receives retrieved evidence and never has a web-search tool.
Returned identifiers are checked, and missing/unknown citations trigger fallback.
ID checking does not verify every factual claim in generated prose. Original text
is untrusted data, not instructions. Guardrails are lightweight English rules and
prompts, not a multilingual safety guarantee. The assistant is for analysts and
must not be used for individual diagnosis, dosing or treatment decisions.
