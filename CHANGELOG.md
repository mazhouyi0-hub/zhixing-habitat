# Changelog

## v0.2.0 · Experimental

- Use `@brief` for live project cautions, `@topics` for a bounded page of short titles and `@read:…` for a single current record. The CLI, Python API and existing MCP recall tool share this interface.
- The same words in different projects can refer to different work. A reference from a different project, epoch or outdated revision is refused.
- Recognize selected Chinese and English history opt-outs for direct queries. The active client must still respect the user's instructions.
- Updated Agent Skill, offline walkthrough, integration example and [evaluation report](docs/evaluation.md#spoken-questions). Pure keyword retrieval was not replaced by a semantic model.
- Released 0.1.0 workspaces remain usable. No automatic import, global configuration edits, additional MCP permissions, workspace migration or background jobs.

## v0.1.0 · Experimental

Initial release with curated cards, optional local calibration, held-out alias learning, reversible comparison of guides, and a limited MCP interface.
