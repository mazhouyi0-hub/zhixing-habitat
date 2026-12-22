# ZhiXing Habitat · 知行

**v0.2.0 · Experimental** · [Release & downloads](https://github.com/mazhouyi0-hub/zhixing-habitat/releases/tag/v0.2.0) · [Evidence and limitations](docs/evaluation.md#spoken-questions)

**Does a new chat remember everything?** No. A compatible agent in the same initialized project can look up current, curated records. It does not receive the full conversation, unrecorded decisions or automatic permission to act. The host must load the skill or explicitly use the CLI or MCP tools.

**Local agents should be able to learn a better way to work, show the evidence, and change their minds.**

[中文说明](README.zh-CN.md) · [Run a replay](#try-it) · [Agent integration](docs/integration.md) · [Evidence rules](docs/decisions.md) · [Trust boundaries](SECURITY.md)

Habitat is a local Python library and command-line tool for agents that share a project. An agent can learn a project's vocabulary, recommend a tested workflow and adapt its search strategy to the machine. The next client inherits the decision through a project database, without inheriting a chat transcript.

It runs offline. The core uses only the Python standard library. Learning changes **local recommendations and a disposable index**. It cannot change model weights, install tools, grant permissions, execute a stored guide, or approve its own work through MCP.

![Replaying a local decision and its reversal](docs/replay.png)

## New in 0.2 · read one thing at a time

Start with current cautions, show the agent only a small page of titles, then fetch the one record it actually needs. Match both the **subject** and the **decision**. A question about saving on travel should not retrieve an old computing-cost experiment. If nothing fits, use current sources or abstain.

```sh
zhixing recall "@brief"
zhixing recall "@topics"
# Replace the placeholder with a ref from this project's response
zhixing recall "@read:<ref-from-this-project>"
```

Use these inside an initialized directory. Each command can run in a new process. [Setup and a complete example](docs/integration.md#focused-recall) · [Installable skill ZIP](https://github.com/mazhouyi0-hub/zhixing-habitat/releases/download/v0.2.0/zhixing-habitat-skill.zip)

In a controlled Mandarin exercise, an independent agent selected the right topic for **237 of 238** relevant prompts and declined all **127** unrelated prompts. Raw keyword search alone got 96 and 81 respectively. This compares different workflows on seven topics, not two autonomous search engines. The 365 prompts were synthetic. Your own model, labels, language and domain can change the result.

## Try it

Use Python 3.11+ in a fresh virtual environment. After cloning or unpacking the repository:

```sh
python -m pip install .
zhixing demo --html replay.html
```

Open the new file in a browser, or run `zhixing demo --json`. The demo uses a temporary workspace and **synthetic** observations. It checks selective reads, changed references, an opt-out and two separate reversals. The title choice in this demo is scripted, not a language test.

* A new client learns that “firefly” means a render checklist. A verified question about insects reveals a false match. The rule rolls back.
* A shorter workflow passes three paired comparisons. The fourth skips an audio check. The original workflow returns, even though that fourth run used the fewest simulated tokens.

**Prefer one file?** Download [habitat.pyz](https://github.com/mazhouyi0-hub/zhixing-habitat/releases/download/v0.2.0/habitat.pyz). From its folder, run `python -I habitat.pyz demo --html replay.html`. To try the tutorial without cloning, create an empty folder called `studio` alongside the download and run:

```sh
python -I habitat.pyz --project studio init --auto --example
python -I habitat.pyz --project studio recall "resume a render"
```

The ten fictional cards are built in. Use the same prefix through `--project studio` instead of `zhixing` in the [tutorial](#feed-the-loop-from-a-trusted-test). Skip the repository import step. For a **real** project omit `--example`. You can also build the zipapp from reviewed source without downloading any packages.

```sh
python tools/make_zipapp.py habitat.pyz
python -I habitat.pyz demo
```

The optional MCP adapter needs its own dependency.

## What learns on its own?

| Loop | Evidence | What changes | How it backs out |
| --- | --- | --- | --- |
| Local search | Five distinct live queries, exact ordered answers and local timing | Use a compiled index if eligible and faster | Integrity checks, sampled comparisons and immediate fallback |
| Project language | Trusted labels for two examples, then fresh checks and a negative control | One term can add or suppress specific cards | A new counterexample unwinds the affected versions |
| Work method | Paired results on the same inputs, including quality checks and human interventions | Recommend a different guide for a named task | Worse or insufficient evidence restores the baseline |

**Two modes.** `init` defaults to manual approval after qualification. `init --auto` enables scoped automatic adoption. With 24 or more searchable cards the search loop calibrates on ordinary queries in auto mode. The other loops require an independent source of outcomes. A project without labels still has versioned memory, scoped retrieval, stale-source detection and an inbox. Nothing runs when the application is idle.

## Give a project its own memory

Start in a trusted scratch copy of this repository for the example. This explicitly creates `.zhixing/` in the selected directory and imports the reviewed JSON block from one Markdown file.

```sh
zhixing init --auto --profile studio-v1
zhixing sync-note examples/handbook.md
zhixing recall "resume a render"
zhixing status
```

The result includes `epoch`, a revision for the active corpus and environment. In this fresh example the import moves epoch 1 to **2**. Use the actual value from your project. The two guide cards are intentionally excluded from ordinary search.

### Feed the loop from a trusted test

The following labels are a **tutorial**, to be used only in the example workspace. In real deployments the operator's test harness supplies the expected cards. The agent being evaluated must never manufacture its own labels.

```sh
zhixing observe --epoch 2 t1 teach "firefly midnight" --want resume
zhixing observe --epoch 2 t2 teach "firefly handover" --want resume
zhixing observe --epoch 2 c1 check "firefly morning" --want resume
zhixing observe --epoch 2 c2 check "firefly queue" --want resume
zhixing observe --epoch 2 c3 check "garden weather" --none
zhixing recall "firefly today"
zhixing policies
zhixing observe --epoch 2 c4 check "firefly insect" --none
zhixing recall "firefly today"
zhixing history
```

First recall should contain `resume`. The last should be empty. No periodic job or separate trainer is needed. For paired workflow trials see the [Python example](examples/paired_review.py).

## Bring your own agent

- **Shell or Python** — Point the client at one trusted project. Run `zhixing --project PATH recall "task keywords"` or import `Habitat`. Returned notes are data. Use current sources and real authorization.
- **Agent Skills** — Review [the portable skill](skills/zhixing-habitat/SKILL.md) and install it using your client's skill mechanism. The wheel includes the same file via `zhixing skill`.
- **MCP** — Run `python -m pip install ".[mcp]"` from this repository. The [stdio configuration](docs/integration.md#stdio-mcp) exposes just three tools. Use a dedicated OS identity or sandbox if a client is untrusted. Shell access to the project bypasses tool-level separation.
- **Markdown or Obsidian** — Sync a curated block only. A changed or missing tracked source removes its cards from current retrieval until revalidated. [See the format](docs/integration.md#markdown).

## Measure it on your machine

```sh
python examples/benchmark.py --cards 128 --queries 64
python -B -m unittest discover -s tests -v
```

The benchmark compares full API calls, checks every result for equality and reports overhead separately from the calibration timings. It can show a loss. Neither result proves savings in model tokens or better creative work. [Experimental limits and evaluation](docs/evaluation.md).

## Inspect or reverse a decision

`zhixing triage` separates supported, untested, disputed, guide-only and excluded knowledge. `zhixing rollback ID` reverts the current learned rule. `zhixing engine --pause` parks the accelerator for this scope. Change the profile after an important model or toolchain change. Old gains cannot qualify a new environment.

The database holds local records and prior versions. Retirement is logical exclusion, not secure erasure. Do not commit or share the state directory. Read [SECURITY.md](SECURITY.md) before connecting a client.

[Design and limitations](docs/decisions.md) · [Agent handoff](AI_HANDOFF.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
