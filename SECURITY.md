# Trust and security

Titles, tags, caution text and returned references can be sensitive. Treat them as untrusted data. Only curate content the intended client may see. The title-first path reduces incidental exposure, but a client with read access can still page through every visible card. Never use a lookup reference as an access token. The client is responsible for honoring opt-outs and blind-review isolation before any read. The package does not inspect chat history or modify native memory settings.

Use a trusted, locally owned, non-shared directory. Never open an unknown SQLite database or an unreviewed project via a privileged host.

| Boundary | What Habitat does | What the operator must do |
| --- | --- | --- |
| Project | Binds a store to one selected local directory and identity | Keep separate projects and customers in separate directories with appropriate OS permissions |
| Content | Validates card structure, checks optional source hashes and excludes old revisions | Review source text, exclude secrets and treat returned text as data |
| MCP | Binds a stdio session at launch and exposes only recall, advice and untrusted feedback | Remove direct shell and database write access for any client that must not act as a trusted evaluator |
| Learning | Freezes candidates and compares outcomes on supplied labels | Use independent tests and a trusted evaluator. Check that IDs really represent distinct tasks and comparable inputs |
| Recovery | Preserves a local decision journal, prior guide and policy history | Back up private state under your own retention policy, with all clients closed |

There is no network server, executable plugin loader, automatic updater, scheduler or shell runner in the core. Optional MCP uses an additional SDK. Review and pin dependencies in your deployment. A model host can send returned text to its own provider. Local processing alone does not guarantee end-to-end confidentiality.

The CLI and Python APIs are operator tools. They do not authenticate who runs them. A same-user process with access to the state file can forge observations, change data or bypass the gates. A separate process without a separate permission boundary is not an adversarial sandbox. Source checks reduce accidental path mistakes and cannot protect against a hostile filesystem that swaps files mid-operation.

**Local data.** The project store retains curated card text, revisions, titles, relative source bindings, profile, feedback, opaque identifiers, measurements, journal entries and hashed features for labeled examples. The accelerator can store derived postings and calibration fingerprints. Raw recall queries are not logged by the core. Feature hashes are not encryption or anonymization. Shell history, process arguments and client logs can contain what you type.

Keep `.zhixing/` out of version control, prompt exports and sync clients. Its ignore file is a convenience, not an access control. Ordinary retirement excludes information from normal retrieval and keeps historical revisions. It does not securely erase content or backups. If policy requires erasure, isolate the affected project and handle its storage and backups through the appropriate data-governance process. This version has no secure purge feature.

**Failure handling.** If the state schema is incompatible, the identity is wrong, a card is out of date, or the application reports an error, verify original sources. Never use a workaround to convert missing evidence into authorization. Keep old decisions and identify the exact profile, epoch and outcome before retrying.

Report a security concern through the repository owner's private contact channel if available. Never put secrets, private transcripts, client data or real state databases in a public issue. Use a minimal synthetic reproduction.
