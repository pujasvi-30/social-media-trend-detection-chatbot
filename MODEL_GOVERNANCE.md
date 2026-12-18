# MedAlert interpretation and governance

## Output hierarchy

The levels in MedAlert are deliberately different:

1. **Source post** — one row from the supplied company dataset.
2. **Canonical post** — a unique post after exact and near-duplicate removal.
3. **Signal mention** — a post-category combination eligible for semantic analysis.
4. **Semantic cluster** — related mentions discovered within a primary category.
5. **Candidate episode** — a time-bounded part of a cluster that meets deterministic watchlist or emerging thresholds.
6. **Surfaced signal** — coherent evidence retained and merged during curation for high-priority analyst review.
7. **Validated signal** — a surfaced signal explicitly confirmed by an authorized human reviewer.

Counts at adjacent levels are not expected to match. A surfaced signal can merge several candidate episodes, and one record can appear in more than one category-specific episode. The candidate-evidence total therefore uses unique record IDs.

## Current interface policy

- The dashboard and High-priority page show surfaced signals.
- Candidate queue shows every scored candidate episode, including episodes that contributed to a surfaced signal.
- Each candidate record is marked retained or not retained in the surfaced layer.
- Audit shows semantic clusters and curation exclusions.
- The interface does not call an automated result validated.
- Human review decisions are exported with the reviewed item type and timestamp.

## LLM boundary

Gemini does not calculate the deterministic scores and does not decide the displayed counts. It receives only retrieved surfaced-signal and candidate-evidence context for free-text explanations. Signal, episode and record citations returned by Gemini are checked against that retrieved context. If validation or the API call fails, the server uses a deterministic fallback.

## Permitted conclusions

MedAlert can support statements such as:

> Four posts across three sources discuss a possible availability problem and the episode meets the configured emerging threshold.

It cannot establish product causality, incidence, prevalence, clinical significance, product quality, a regulatory safety signal, diagnosis or treatment guidance.

## Production controls still required

Before deployment beyond a controlled prototype environment, add organizational authentication, role-based authorization, encrypted secret management, HTTPS, PostgreSQL-backed review history, immutable audit logging, monitoring, backup/restore, model-version approval and a documented human escalation workflow.
