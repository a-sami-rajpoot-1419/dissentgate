# Decisions

Newest first. Entries are not rewritten; a changed decision gets a new entry.

| Date | Decision | Reason | Decided by |
|---|---|---|---|
| 2026-12-23 | Scope approved, with a new name and legal pages added | Owner's instruction | Owner |
| 2026-12-23 | Project renamed to **DissentGate** | The earlier name matched a live US trademark for threat-detection software (reg. 3533187) and existing fraud products | Owner |
| 2026-12-23 | Models other than LightGBM are stored as plain number arrays instead of ONNX | Safe to load, fewer dependencies, and one scoring code path for tests and the app | Agent, under the scope |
| 2026-12-23 | Domain is payment decisions: approve, block or ask a person | Fits the owner's work in payments; public data exists | Owner |
| 2026-12-23 | Success includes useful negative findings; the main goal is a consensus method that works on an unseen dataset | Keeps the work honest and valuable either way | Owner |
| 2026-12-23 | A failure leads to diagnosis and a fix, not to abandoning the project | Owner's instruction | Owner |
| 2026-12-23 | Version 1 includes a frontend, a backend and stored data | Owner's instruction; replaces the "no database" idea in the research page | Owner |

## Name check, 23 December 2026

"DissentGate" had no exact match in the USPTO trademark search, TMview, PyPI, npm, GitHub or Hugging Face, and the .com, .ai, .io and .dev domains had no registration record.
Live US marks seen for "Dissent" cover beer, clothing, firearms, music and similar goods.

Known similar name: a research repository called "Dissent-Gated Consensus" (language models answering questions, June 2026). Our report must cite it and explain the difference.

This was a search, not legal clearance. A lawyer should check before any commercial use.

## Still needed from the owner

- Acceptance of the Kaggle IEEE-CIS rules, before stage 1.
- Questions 5, 6 and 7 in section 12 of the [scope](SCOPE.md).
