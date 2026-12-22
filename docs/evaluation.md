# How to test Habitat

## Spoken questions

**Experimental 0.2.0.** We tested one local corpus of seven curated topics. One independent agent saw short titles, tags and a shuffled batch of synthetic Mandarin questions. It could pick one topic or abstain. It did not receive the expected answers or card bodies. The evaluator then resolved its choices against the scoped records. The baseline was direct lexical retrieval over the same questions and cards. The comparison adds agent judgment. It does **not** establish an improvement in the lexical ranker alone.

| Split | Relevant questions | Raw first hit | Guided choice | Unrelated questions | Raw abstention | Guided abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing regression cases | 21 | 12 | 21 | 8 | 5 | 8 |
| A | 35 | 13 | 35 | 21 | 12 | 21 |
| B | 42 | 15 | 42 | 21 | 17 | 21 |
| C | 56 | 22 | 56 | 28 | 16 | 28 |
| D | 49 | 19 | 48 | 28 | 17 | 28 |
| E, previously unseen | 35 | 15 | 35 | 21 | 14 | 21 |
| Total | 238 | 96 | 237 | 127 | 81 | 127 |

What the numbers cover:

- A–D informed earlier unsuccessful dictionary experiments. Treat them as regression evidence. E was held out from that tuning. The agent answered in one batch, not 365 independent conversations. The single missed positive concerned a usability regression after a client update.
- On the original workstation, replaying the fixed choices through a separate companion Wiki returned 203 excerpts, 34 source-only pointers and 128 abstentions. A pointer still needed verification. The public package selects curated cards, not private Wiki files. No private card deck, workspace index or transcript ships here.
- One paired offline exercise compared a complete background brief with a focused safety brief. Both agents finished five tasks without mid-task help. One blinded judge scored both four-shot written storyboards 9/10. This small test covers written planning and decision behavior, not final video quality or long-term autonomy.
- These historical checks used the staged title selector. The public release has separate package tests. The offline demo has scripted choices and cannot reproduce the agent-judgment benchmark. The private evaluation corpus is not distributed. No claim is made for unrelated domains, other models, automatic memory inheritance, production cost, token savings or revenue.

To repeat the method on your own material, freeze a card set, profile and acceptance criteria. Have one person or agent create labeled paraphrases and plausible negatives. Give a separate agent only shuffled prompts and the current title list. Record choices *before* revealing labels. Score exact first hits and correct abstentions separately against ordinary recall. Include cases where the safer result is no match. Then verify the actual referenced evidence, obsolete versions, cross-project attempts, time, workload and finished output. Keep additional fresh holdouts for every tuning round.

## Claims you can falsify

| Hypothesis | Procedure | Failure |
| --- | --- | --- |
| Project boundaries hold | Initialize two roots with the same handbook. Teach an alias in one. Start fresh processes in both. | The other root inherits the alias, policy or feedback. |
| Learning needs new evidence | Supply the three probes first, then two teaching examples. | Earlier probes qualify the newly fitted rule. |
| A loop can change its mind | Run `zhixing demo --json` and inspect the counterexample, pending feedback and fourth pair. | A cheaper failed check wins, feedback becomes a label or the false alias persists. |
| A stale source cannot advise | Hash-bind a card, edit the source and retry in the same process. | A previous body still appears as current. |
| The optimization is worth keeping | Run the benchmark at several sizes. Repeat on the target machine and include cold requests in deployment decisions. | Different results or higher total latency on the intended workload. |

## Local timing, with a counterexample

Historical v0.1.0 run on Windows x64 and Python 3.13.5, generated cards, no LLM or remote calls. Each size uses the same sequence in a plain and automatic workspace. The order alternates. All 69 queries per size returned equivalent results after removing the engine identifier. The first five queries are excluded from the timing columns. Numbers are **microseconds per Python API call**, not tokens, CLI startup, total work time or a performance guarantee.

| Searchable cards | Plain median | Automatic median | Plain mean | Automatic mean | Plan after calibration |
| ---: | ---: | ---: | ---: | ---: | --- |
| 8 | 449 | 465 | 568 | 543 | Plain |
| 24 | 1,187 | 525 | 1,397 | 786 | Compiled |
| 32 | 1,653 | 538 | 1,846 | 879 | Compiled |
| 128 | 5,951 | 1,433 | 6,430 | 2,375 | Compiled |
| 500 | 23,187 | 4,850 | 24,758 | 6,713 | Compiled |

Local timing varies. An early prototype persisted a counter on every query. At 8 cards, even with faster lexical matching, the full API median increased from 544 to 2,878 microseconds. That result changed the implementation. Hot reads no longer commit a per-query counter, and small collections stay on plain retrieval. The calibration gate measures the lookup portion only. Five calibration writes and index construction may never pay for themselves in a short session. To measure a particular application, time the whole job, including startup, training and I/O.

Reproduce from a checkout with the package installed:

```sh
python examples/benchmark.py --cards 8 --queries 64
python examples/benchmark.py --cards 128 --queries 64
python examples/benchmark.py --cards 500 --queries 64
python examples/paired_review.py
python -B -m unittest discover -s tests -v
```

A skipped optional MCP test means that transport was not checked in that environment. Install the MCP extra and run the suite again to exercise the real subprocess handshake. Do not enable a review service or use private data for these tests.

## Evaluate outcomes in your own project

1. Choose representative tasks and fix the acceptance checks, inputs, model profile and allowed tools before comparison.
2. Compare the original workflow and candidate in isolation. Preserve unknown measurements as null. Count every human intervention, including corrections.
3. Keep actual deliverable checks independent. For media this can include full playback, listening and visual continuity checks. Retrieval accuracy is a separate measure.
4. Keep testing after adoption. Supply negative examples, failures, updated facts and changed sources. Retain the earlier baseline and distinguish test fixtures from user acceptance.
5. When models or tools change, run `profile` with a new identifier and collect new evidence.

## Related work

- [Agentic Context Engineering](https://arxiv.org/abs/2510.04618) explores evolving context. Habitat keeps a small, explicitly selected project corpus and changes sparse lexical rules.
- [LongMemEval](https://arxiv.org/abs/2410.10813) motivates testing updates and abstention independently from ordinary hits.
- [Hermes Agent Self-Evolution](https://github.com/NousResearch/hermes-agent-self-evolution) and [GEPA](https://github.com/gepa-ai/gepa) explore optimization of agent artifacts. This release avoids generated executable content and model-based evaluators.
- [OpenAI harness engineering](https://openai.com/index/harness-engineering/) and [Anthropic context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) informed the short entrypoints and explicit evidence checks.
- [Agent Skills](https://agentskills.io/specification) and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) provide integration conventions. The core has no model SDK dependency.

These are design references. This project has no affiliation with their authors. The benchmarks here do not measure performance against those projects.
