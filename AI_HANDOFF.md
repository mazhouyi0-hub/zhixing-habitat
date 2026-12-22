# Agent handoff · v0.2.0 experimental

Use the [focused recall workflow](docs/integration.md#focused-recall). A fresh chat can query current, curated evidence only if its client actually connects to the same project. Never assume that history, authority or approval travels with a reference. The client, not Habitat, interprets natural-language intent.

Goal: make a local agent's decisions measurable and reversible across clients sharing a trusted project.

1. Read [the quick start](README.md) and [trust model](SECURITY.md). Do not load private project state for a code review.
2. Use a clean Python 3.11+ environment. Install with `python -m pip install .`. For stdio coverage use `python -m pip install ".[mcp]"`.
3. Run `zhixing demo --json`, then `python -B -m unittest discover -s tests -v`. Use synthetic temporary projects for changes. Treat skipped tests as gaps. Never rely on a previous run for a different version.
4. Check [the acceptance rules](docs/decisions.md) and [measurement limits](docs/evaluation.md). Report changes, raw outcomes and residual limitations.

## Code map

- `store.py` owns SQLite, identity, file checks and transactions. `catalog.py` owns card revisions and the feedback queue. `notes.py` parses a reviewed note block. `focus.py` handles opt-outs, caution pages, titles and selective reads. Keep guide text out of these responses.
- `retrieval.py` and `learning.py` implement lexical matching and policy selection. `accelerator.py` changes only how matches are computed.
- `paired.py` judges comparable outcomes. `habitat.py` is the public facade and handles guide selection.
- `cli.py` exposes operator commands. `mcp_server.py` deliberately has fewer powers. `demo.py`, `report.py` and `assets/` provide a reproducible demonstration.
- `tests/`, `examples/`, `tools/make_zipapp.py` and `skills/` are public. Keep bundled skill and handbook copies identical.

## Current limits and useful next work

The lexical learner may miss paraphrases. Eligibility changes invalidate the whole evidence epoch. An observed performance improvement is not a verified gain in full task quality. A useful next experiment is to compare whole-job latency and correctness across many independent projects and model profiles. Preserve negative results. Avoid automatic privilege growth, unreviewed data ingestion and unbounded background work.
