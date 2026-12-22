# Connect a client

The core runs offline on Python 3.11+. Pick a trusted project directory. Do not point the tool at a drive root, an unreviewed checkout or a user's home directory. Reuse one explicit project root across clients that are allowed to share those records. Different clients with the same OS access to that root are in the **same trust domain**.

## Terminal

Use a new virtual environment and install from the checkout with `python -m pip install .`. The release wheel can also be installed without network access using `python -m pip install --no-index --no-deps zhixing_habitat-0.2.0-py3-none-any.whl`. For the portable zipapp use `python -I /path/to/habitat.pyz` in place of `zhixing`.

```sh
zhixing --project /path/to/project init --auto --profile setup-v1
zhixing --project /path/to/project put receipt --title "Render receipt" --body "Find the existing job before sending another." --source handbook --tag recovery
zhixing --project /path/to/project recall recovery
zhixing --project /path/to/project feedback "The review checklist was missing."
zhixing --project /path/to/project inbox
```

Each command is one local operation. Global options such as `--pretty` and `--project` go **before** the subcommand. Successful data commands write UTF-8 JSON. Statistics and query results are different outputs. A refusal exits with code 2. Inspect `status`, `policies`, `history` or `comparison` before repeating an uncertain write. Reusing an unchanged observation ID with the same data is idempotent within its epoch.

## Focused recall

For a new chat, confirm the same project path. Installation alone does not load the skill, create a project, import private chats or instruct the client to call the tool. In a fresh trusted scratch directory, run `zhixing init --example` once. Open a new terminal in that directory, then run:

```sh
zhixing recall "@brief"
zhixing recall "@topics"
```

Check project rules and current task state separately. The first result contains live caution cards only. A missing or expired caution grants no privileges. Follow every `next` for the safety brief. If a caution cannot fit, raise the budget up to 4000 or consult its original source.

For a question about resuming a render, find the title with the matching purpose and copy its complete `ref` unchanged. Run `zhixing recall "@read:<replace-with-returned-suffix>"`. A different question about permission to publish needs a different card. Decline to import assumptions when nothing fits. For an ordinary keyword lookup, `zhixing recall recovery` still uses the existing lexical engine.

| Query for CLI, Python or MCP | Response | Boundary |
| --- | --- | --- |
| `@brief` | Live caution cards, no other bodies | Project reminders only. No access to model instructions or platform permissions. |
| `@topics` | Short titles, up to two short tags and opaque references | No bodies or experimental guides. Use `next` to see more. |
| `@read:…` | One matching card, or a refusal | Bound to database identity, current epoch, card key and revision. Refresh the title page after a change. |

Focused pages contain at most eight records, subject to `budget`. The ordinary ranker's `limit` does not paginate these commands. A selected card that is too large is omitted intact. Check `omitted` and never interpret missing content as approval. Pass the complete `next` cursor as the next query. Its project identity, epoch, command and offset are checked on use. If it is stale, start again with `@brief` or `@topics` so a moved caution cannot be skipped. References and cursors are lookup keys, not authentication mechanisms.

If the user opts out of history, skip retrieval altogether. A limited Chinese and English matcher can return `mode=no_history` for a single direct query (for example `请勿读取记忆`). The server cannot infer an unforwarded instruction from a previous message. The host must enforce opt-outs across turns, tools and any native memory system. Never forward private messages to test this.

Try [the isolated example](../examples/focused_recall.py) for a real re-open, a selected read, a second project and a changed source. The example uses an explicit selection, not hidden inference.

### Upgrade from v0.1.0

Back up local state with clients closed. Upgrade the package in the same environment, replace any installed skill copy after reviewing it, and reconnect persistent MCP clients when convenient. No schema migration is required for a released v0.1.0 database. Start in the original directory and verify `zhixing status` before using it. Do not run `init` on an existing store.

## Python

```python
from pathlib import Path
from zhixing_habitat import Habitat

root = Path("my-project")  # already initialized
with Habitat(root) as h:
    context = h.recall("recovery")
    # Extract only the cards your client needs. Do not execute their contents.
    print(context["cards"])
    h.feedback("The guide should mention reconnecting.")
```

### Operator-owned evaluator

Save the `identity`, `epoch`, `profile` and input identity before work starts. A trusted application should supply labels only after comparing a result with its independently known requirements. A signature or successful exit code alone does not prove the result is correct.

```python
def record_expected(root, project_id, epoch, task_id, split, keywords, correct_ids):
    from zhixing_habitat import Habitat
    with Habitat(root) as h:
        if h.identity != project_id:
            raise ValueError("project changed")
        return h.observe(case=task_id, split=split, query=keywords,
                         want=correct_ids, epoch=epoch)
```

Route representative training examples to `teach`. Keep distinct questions aside as `check` and release them **after** the candidate freezes. Include negative controls. Do not reuse a paraphrase of a teaching case as independent evidence. In manual mode, inspect `policies`, then run `evolve --approve ID` only for a ready rule. Reversion on a trusted regression applies even to manually approved rules.

### Paired work

Run [paired_review.py](../examples/paired_review.py) for a complete executable example. In a project with two guide cards, register their IDs, metric and required checks before measuring. This example uses the fictional handbook.

```sh
zhixing track review full brief --checks picture audio --metric tokens
zhixing advice review
```

For each independent work item, feed a JSON object to `zhixing pair review --epoch 2` via UTF-8 stdin. Replace 2 with the epoch that was recorded before the experiment. In PowerShell use `Get-Content -Raw -Encoding utf8 pair.json | zhixing pair review --epoch 2` and ensure the pipeline encoding is UTF-8. This example is synthetic.

```json
{
  "case": "cut-1",
  "input_id": "cut-1-v3",
  "baseline": {"input_id":"cut-1-v3","checks":{"picture":true,"audio":true},"interventions":0,"tokens":1000,"elapsed_ms":null},
  "candidate": {"input_id":"cut-1-v3","checks":{"picture":true,"audio":true},"interventions":0,"tokens":700,"elapsed_ms":null}
}
```

`comparison review` shows per-case results. In manual mode use `set-track review approve --epoch 2` after qualification. To reverse it, run `set-track review rollback --epoch 2`. Keep reporting new paired results after promotion. The app cannot detect unseen failures.

## Markdown

Use an existing local note or Obsidian note inside the selected project. Review **one** fenced block with a JSON array of 1–100 cards. Start the marker at the beginning of the line. The rest of the file is hashed for freshness and never added as memory text.

````markdown
# Notebook

```zhixing
[
  {"key":"review","title":"Sound check","body":"Listen through the final cut.","source":"Manual 1","kind":"method","tags":["audio","听音"]}
]
```
````

Use `zhixing sync-note notes/review.md` after reviewing the source. Only the explicitly named file is read. Sources must be UTF-8, at most 2 MB, project-relative, with forward slashes and no hidden components or linked files. A missing file or digest mismatch excludes its existing cards on read. Resync creates new revisions. A removed entry remains unusable while its fingerprint differs. Use `retire KEY --if-rev N` for lasting removal. A note cannot take over another source's key or revive a retired card.

Alternatively pipe a JSON array to `zhixing load` for an atomic batch of up to 500 cards (2 MB input limit). Each has `key`, `title`, `body`, `source`. Optional fields are `kind`, `tags`, `expires`, `watch` and `if_rev`. A source label is display text. Only `watch` and synced Markdown bind a file. Give a future UTC date for `expires`; that day is excluded. Use `cards` to read the current revision before revising an existing key. Use local labels rather than personal paths.

## Agent Skills

Copy the reviewed [skill folder](../skills/zhixing-habitat/) using your agent's supported installation workflow. Ensure the CLI is on that client's path or connect MCP. A file on disk does not establish that a client discovered, loaded or followed it. Test from a new session in an isolated project.

## Stdio MCP

Install the optional extra in a dedicated environment with `python -m pip install ".[mcp]"`. Configure an MCP-compatible host to launch the following **local process**, replacing both paths. Check your client's own schema. It may not use this JSON wrapper.

```json
{
  "mcpServers": {
    "zhixing": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["-I", "-m", "zhixing_habitat", "--project", "/absolute/path/to/project", "serve"]
    }
  }
}
```

On Windows use the environment's `Scripts/python.exe`. Start only after initializing the project. Three tools are available:

| Tool | Arguments | Result |
| --- | --- | --- |
| `habitat_recall` | query, optional limit and budget | Keywords, `@brief`, `@topics` and `@read:…` via the same tool |
| `habitat_advice` | track | Current guide, selected by the evaluator |
| `habitat_feedback` | note | Pending receipt, never approval |

MCP has no training, approval or arbitrary path tool. Server startup binds a canonical directory and an identity. Replacing the workspace requires a restart. The transport uses stdio only. The client controls what it passes to any model, including remote ones.
