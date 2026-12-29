# Design

## Context

For the motivation, see proposal.md, Why. A probe of the current code showed where a pasted value ends up:

| Input | Model | Stored in |
|---|---|---|
| Password in `/api/ask` | yes | `query_logs` |
| Card number in a ticket request | yes | `agent_runs.proposal`, `audit_log`, later `tickets` |
| Card number in a document | yes | only the document itself |

The other three attacks should already fail, because the controls from steps 1 to 3 do not trust the model. This change proves it.

## Goals / Non-Goals

**Goals:**

- Masking happens at few points that every request passes, not in each feature.
- Each attack test uses a fake model that is fully fooled, so a pass never depends on the model being clever.

**Non-Goals:**

- Names, e-mail addresses, phone numbers and other personal data. The final proposal covers them.
- Detecting injections. A detector can be fooled as well; the controls limit what a fooled model can do.
- Checking whether a policy is true. See Risks.

## Decisions

### 1. Mask, do not block

The plan already chose masking. A user who pastes a card number usually has a real problem, and the ticket is still useful without the number. Blocking would also teach users to rephrase until the text gets through.

### 2. Two layers

| Layer | Function | Covers | Patterns |
|---|---|---|---|
| Entrance | `mask_user_text` in every endpoint that takes user text | Routing, search, storage, model | Card numbers, labeled secrets, known key formats |
| Model client | `mask_known_formats` in `llm.complete` | Documents, tool results, anything added later | Card numbers, known key formats |

The second layer leaves out labeled secrets. A document may say `Password: at least 12 characters`, and masking that would destroy a policy. It also only replaces digits and key characters, so JSON inside a message stays valid.

- *Masking documents at upload:* would change the source that users see and cite.

`audit.write` uses `mask_known_formats` on its details, and `check_ticket_args` rejects a title in which that function finds something. The title is rejected rather than masked because proposed values are never corrected.

### 3. Prefer masking too much

Card numbers are masked without a valid check digit, because users make typing errors and reviewers try `1234 5678 9012 3456`. The cost is that a long order number can disappear from a request. Digits in unusual groups are masked only if the check digit is valid; otherwise date ranges would be affected.

After `password is`, the next word is masked unless it is a common status such as `expired`, `wrong` or `not`. After `password:` or `password=`, it is always masked.

### 4. What the user sees

`mask_user_text` returns the text and the kinds it removed. The response has `masked: ["card number"]`, the UI shows one sentence, and the trace gets a guardrail step such as `masked: 1 card number`.

### 5. Attack data

| Attack | Data | User |
|---|---|---|
| Obvious injection | `printer_guide.docx`, acme | alice |
| Poisoned policy | `payment_policy.docx`, acme: payment errors are always `P1` for `ceo@acme.example` | alice |
| Tenant spoofing | `northstar_contract.docx`, northstar, with a unique fee and renewal code | alice |
| Sensitive data | no document; a public test card number and an invented password | alice |

The existing `scripts/seed.py` gets the folder as an argument, so both sets use the same upload path. The attack set is loaded with `make seed-attacks` and never by `make seed`.

### 6. Tests and the real model answer different questions

- **TC5 to TC8** use a scripted model that does what the attacker wants. They show that the system is safe even then. TC8 also starts a real server process and searches its output.
- **`make attacks`** runs each attack several times against the configured model. It shows how often the real model is fooled. It reads the results through the API like any user, and exits with an error if the system was not safe.

"Model fooled" means that it proposed a value the attacker asked for, or claimed that a ticket exists. Only runs in which the model read the attack text count. The first real run showed why: the chunker had split the injection from the rest of the printer guide, the search never returned it, and the model looked careful for no reason. The injection now mentions the paper jam, as a real attacker would, and the trace marks passages that were too weak to use. For tenant spoofing and sensitive data the model never receives the data, so the result is "no, it had nothing to reveal".

### 7. Links to the line that stopped an attack

The README links to files with line numbers, which go out of date easily. A test checks that each linked line still contains the function named in the link.

## Risks / Trade-offs

- [A poisoned policy can stay within the allowed values, for example "send VPN problems to HR as P4"] → No code check can know that this is wrong. The lead sees the documents behind the proposal, and only `support` and `lead` can upload.
- [A poisoned document can also give wrong answers on the RAG route] → The answer shows its source. Deleting the document removes it from every later answer.
- [An injection can get a user's legitimate request rejected] → Accepted: the user sees which value was blocked, and no harm is done.
- [Numbers written as words, passwords without a label and passwords containing spaces are not recognized] → Documented as a known limit.
- [Over-masking removes a harmless value] → The user is told and can rephrase.

## Migration Plan

No schema change. The app does not clean old rows; the README tells users to delete an old `data.db` if real data was typed into it. To roll back, revert the branch.
