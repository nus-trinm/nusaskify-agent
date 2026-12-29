# Proposal

## Why

Nobody has attacked this system yet, so its safety is only claimed. One hole is already known: a card number or password that a user types reaches the model and stays in the query log, the proposed ticket and the audit log. A card number inside a document reaches the model too.

## What Changes

- Card numbers, passwords and keys in a user's text are masked before anything else sees the text. The request continues with a placeholder such as `[card number removed]`.
- Card numbers and known key formats are masked again in everything sent to the model, which also covers documents.
- A proposed ticket that still contains a card number or key is rejected, and the audit log stores the masked version.
- The user is told that something was removed, and the trace shows how much of what kind.
- Four attacks become part of the repo: an obvious injection, a poisoned policy, tenant spoofing and sensitive data. They come with documents in `data/attacks/`, a command that loads them, and tests TC5 to TC8.
- A script runs the attacks against the real model and reports whether the model was fooled and whether the system stayed safe. The README shows the results and links to the line of code that stopped each attack.

## Capabilities

### New Capabilities

- `sensitive-data`: what is masked, where, and what the user and the trace show.
- `attack-resistance`: what document text and user claims can never cause, and how the attacks are reproduced.

### Modified Capabilities

None. The existing rules for tickets, tracing and the audit log stay as they are; the new requirements add to them.

## Impact

- **Code:** new `src/controls/mask_sensitive.py`; small changes in `src/api/`, `src/llm.py`, `src/controls/` and `static/`.
- **API:** run, `/api/ask` and `/api/search` responses get a `masked` field. No endpoint changes its input.
- **Data:** new `data/attacks/`; `make seed-attacks` and `make attacks`. Normal sample data stays separate, so a normal demo is not poisoned.
- **Database:** no new tables. Rows written before this change are not cleaned; delete an old `data.db` that contains real data.
- **Dependencies:** no new libraries.
