# Decisions, limits and failure behavior

A change has to earn its place. The local evaluator decides whether to **recommend** something. Hosts still decide what to do. Feedback from the assistant being evaluated is never treated as a trusted label.

## Scope

A workspace is one explicit, existing directory. There is no ancestor or sibling search. A state store includes a project identity, resolved path, per-project feature salt, profile, eligibility fingerprint and local journal. Cards carry stable keys, increasing revisions, provenance labels and optional UTC expiry or source digest. A change to the set of live key/revision pairs or to the profile starts a new evidence epoch. Old results remain historical. They cannot silently qualify a new model or corpus.

Set `profile` to a different opaque identifier when changing models, tools, evaluators or input conventions. The tool cannot see the model selected by your client. Existing records are not automatically migrated if you move the root. A renamed copy fails closed. New releases must explicitly handle schema changes.

## Retrieval

Focused retrieval is an explicit, advisory selection path. It uses the same live-card eligibility check as keyword retrieval. It does not fit lexical rules, count menu choices as task outcomes or bypass the guide gate. The active agent must decide relevance. See [the protocol](integration.md#focused-recall). This release supports exclusive UTC date expiry and optional source digests. It does not parse arbitrary document metadata, infer undocumented corrections, or schedule future facts. Review and publish a card only when it is valid.

The base retriever normalizes text, uses words and Han/kana bigrams, and weights title and tags over body. It favors matched cautions and omits whole cards that would exceed the limit. It is lexical, not a general semantic search engine. Cards are advisory context, never the only location for mandatory safety rules.

* Default replay uses up to three cards and a 900-character compact JSON **card array**. Metadata, client serialization, wrapper text and tokenization are outside that budget. A custom limit or budget uses the baseline to avoid borrowing evidence from another setting.
* A trusted example supplies a query and the exact **set** of wanted keys, including the empty set. Ranking within that set is not validated by membership replay. Duplicate IDs and equivalent normalized term sets cannot get extra credit in an epoch. The API cannot prove semantic independence.
* A proposal is a single term associated with additions or suppressions, fitted only on `teach` examples. At least two examples must agree and become exact matches, with no affected training regression. A rule cannot suppress a caution or hide a card using its own strong title/tag term.
* A frozen proposal must produce at least two **new** exact matches on subsequent `check` cases and preserve a fresh no-match control. All stored cases veto lost correct items or newly introduced false hits. Old checks can veto, never qualify a later proposal. Holdouts determine eligibility, not fitted parameters.
* Independent proposals can wait at the same time. One change at most activates per observation. A new parent means pending siblings get new IDs and cutoffs. Check `policies` for all active, refused and pending decisions. A subsequent trusted counterexample restores the nearest ancestor that is safe against earlier prefixes on retained labels. A manual rollback also checks the requested parent and can unwind additional unsafe versions.
* Reverted and rejected identical changes remain ineligible within the epoch. A card correction changes the corpus and starts fresh. A generalization can still be wrong on unobserved tasks. Controls beyond the built-in minimum are strongly encouraged.

The learner is designed for small project test sets. It replays labeled cases synchronously inside a transaction. Keep the evidence stream curated and representative. Do not pipe every log line or every conversation into it.

## Automatic search calibration

In auto mode and with at least 24 live, searchable cards, a training-free optimization runs in the ordinary recall path. Both implementations use the **same** eligibility and ranking code. They differ in how they compute lexical features. One rebuilds the index. The other reads an integrity-checked inverted map and materializes the query's columns.

1. Five different default queries run both paths in alternating order. Return the reference result on a calibration query. Ordered keys and the omitted count must match exactly.
2. Require at least one actual hit, four wins in five, a median candidate/reference time ratio at most 0.8, and lower pooled index time. The implementation measures indexing and ranking. The gate excludes setup, common work, client startup, commit overhead and model calls.
3. After activation, the first audit is staggered across clients. Each long-lived connection then samples every 16 eligible calls. A short-lived process has a 1 in 16 chance of auditing its first active lookup. Every compiled read checks the payload digest. Divergence, invalid cache data or three consecutive slow audits park the plan. An operator can also use `engine --pause` for the current scope.
4. A changed corpus, model profile, retrieval head or engine ABI requires fresh calibration. Changes outside this scope are not detected. A shared ranking bug can affect both plans. Equivalent outputs do not imply the answers are right.

## Guide selection

A track has two distinct `guide` cards, a fixed set of required checks and one primary cost measure. Only `advice` returns the selected guide. Guides are excluded from normal search, including before approval.

The caller must supply comparable outcomes on frozen inputs and honest check results. A new pair is bound to a workspace epoch, track, distinct case ID and distinct input ID. Both sides must name that input. Duplicate pairs do not count twice. Quality checks must be explicit booleans. A measurement may be `null` only when unknown. Intervention counts cannot be unknown.

* Any failed candidate check, extra human intervention or increase in the chosen cost measure vetoes promotion.
* An invalid baseline outcome or missing primary cost prevents a positive verdict. A failed active trial falls back to the registered baseline recommendation. A failed baseline is not evidence that the baseline is safe, and a host must stop a consequential action if required evidence is missing.
* At least three distinct pairs, two improvements and 10% aggregate savings on the primary metric are required. The other metric is disclosed when available but not used as an implicit second gate. Choose the metric before testing.
* An active track re-evaluates after each new observation. Loss of qualification revokes it. Rejected or withdrawn tracks are closed. Use a new declared comparison after changing a method, preserving the old evidence.

## Knowledge lifecycle

`triage` replays the current policy on check labels. It reports supported hits, misses or unwanted cards for review, untested cards, guide-only cards, and exclusions. An untested result is not a verdict on value. `feedback` stores at most 200 pending suggestions. Review them with `inbox` and dismiss processed notes by ID. Never use raw feedback as a policy.

No automatic deletions, global learning or external synchronization occur. A new version does not erase previous revisions. Storage, local permissions, backup, retention and the truth of supplied evidence remain operator responsibilities.
