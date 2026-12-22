# Contributing

Start from a small reproducible case. Describe the current result, the expected behavior, and a case where the new behavior should *not* apply. Use only public, synthetic data.

For code changes, run the commands in [AI_HANDOFF.md](AI_HANDOFF.md). Run `ruff check --config pyproject.toml src tests examples tools` and `ruff format --check --config pyproject.toml src tests examples tools` if Ruff is available. Report the Python version, platform, checks and skips. Changes to selection or retrieval should include a negative control, a regression case and a recovery path.

Keep the core standard-library-only. Test optional integrations separately. Maintain one scope per project, keep labels independent of suggestions, and preserve unknown measurements. Changes to the state schema need an explicit compatibility decision and recovery guidance.

Never attach a real workspace, database, raw conversation or credentials to an issue. See [security guidance](SECURITY.md). Contributions are made under the repository's [MIT license](LICENSE).
