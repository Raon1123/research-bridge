# Audit 2026-12-02: path policy, withheld filter, node approval

Scope: `rb_node/paths.py`, `rb_node/withheld.py`, `rb_node/approval.py` and their callers (`remote.py`, `rb_host/jobs.py`). Read-only review plus local reproduction against the modules directly (no node1, no SSH). Reproduction scripts are kept outside the repository; each result below was produced by calling `mask_text`, `check_file`, `PathPolicy.resolve_read` and `approval.check` with the fallback patterns only.

Status: W1–W7 fixed in `rb_node/withheld.py` (see "Fix applied" below). A1 and A2 decided on 2026-12-02: A1 keep the lockout, A2 accept; no code change.

## 1. Path policy (`PathPolicy`): no defect found

Refused as intended: `..` leaving the root, a sibling directory sharing the root's name prefix, an absolute path, a NUL byte, `C:x` (drive-relative), and a symlink inside the root that points outside it. `data/./x`, `data//x` and a trailing `/` resolve to the file inside the root, which is correct. Remaining theoretical gap: the check uses `realpath` and the file is opened later (time-of-check to time-of-use); exploiting it needs the ability to create symlinks inside a read root, which no bridge op grants. Not a finding; noted.

## 2. Withheld filter: matches the literal text only

Fallback patterns tested (`H108N`, `pp_seedext`, `cleanr1_`, `pp_ltf_`, `EXP-013.*seed...`). A line containing the name survives `mask_text` (and `check_file` returns `ok` for `.tex` and `.md`) when the name is written as:

| ID | Form | Realistic? |
|---|---|---|
| W1 | LaTeX or Markdown escaped underscore: `pp\_seedext`, `cleanr1\_`, `pp\_ltf\_a`, `seed\_5` | Yes. TeX and Markdown documents escape `_` routinely. Highest priority. |
| W2 | JSON or XML character escapes: `H108N` in `.json`, `H&#49;08N` in `.svg` | Yes for machine-written files; the viewer decodes them. |
| W3 | Case: `h108n` | Yes (file and column names). Name check and content check are case-sensitive. |
| W4 | Compatibility characters: fullwidth `Ｈ１０８Ｎ`; a combining mark after `H`; Cyrillic `Н` | Low; needs intent. |
| W5 | LaTeX spacing or hyphen hints: `H\-108N`, `H{}108N` | Low. |
| W6 | Name wrapped across a line break (`pp_seed` newline `ext`); `EXP-013` and `seed_5` on different lines | Medium: tables and wrapped paragraphs. Matching is per line. |
| W7 | Fallback `EXP-013` pattern needs `seed` directly followed by an optional `_`/`-` and a digit: `seed 5`, `seed=5`, `seeds 2-9` are not matched | Medium. The fallback is a floor; the real families come from the pattern file, which is not part of this audit. |

Already handled and confirmed: soft hyphen and other format characters, NUL bytes (so UTF-16 text), line and paragraph separators.

Suggested direction (not applied): match on a normalized copy in addition to the raw text. Normalization: NFKC, case fold, remove `\`, remove combining marks, decode JSON `\uXXXX` and XML `&#N;` for the text types that use them, and treat whitespace and `_`/`-` between name parts as interchangeable. Keep the current raw checks. Cost: more false positives, which fail closed. A test list from the table above would pin it. Decide per item whether a false positive on, for example, case folding is acceptable.

### Fix applied

`Withheld._hit` now runs the raw check as before, then the patterns case-insensitively on a normalized copy (`_normalize`): JSON `\uXXXX` and HTML/XML entities decoded, TeX spacing macros, `{}` and backslashes removed, NFKC applied, Cyrillic lookalikes of Latin letters mapped, combining marks and C-category characters dropped. `mask_text` also tests each pair of adjacent lines joined (W6), only when the whole text with newlines removed hits. `check_file` uses `mask_text`, so text files get the same treatment. `name_hit` also tests the path with backslashes kept. The fallback `EXP-013` pattern is now `EXP-013.*seeds?[\s_=:\-]*([2-9]|\d{2,})` (W7); `AGENTS.md` carries the new text.

Verified: all 17 reproduction strings of the table are now blocked; benign lines (`EXP-013 seed_1`, `EXP-013 seed 0`, `EXP-012 seed 5`, `H108`, `pp_seed`) still pass; `tests/test_withheld.py` 27 passed; the full suite fails the same 194 tests with and without the change (all Windows environment errors: missing `pwd` and file-locking modules); 200,000 lines take 1.4 s against 0.4 s before.

Not covered: an anchored pattern (`^`, `$`) from the pattern file can differ between the pair test and the whole-text gate; lookalikes outside the 17 mapped Cyrillic letters (Greek, other scripts); names split across more than two lines; encodings other than the ones listed (base64, URL percent-encoding, HTML named entities beyond what `html.unescape` knows). The hub-side suite did not run here; run it on the hub before merging.

## 3. Node approval (`approval.py`)

- **A1, availability, medium; decision: keep the lockout.** Five wrong keys start a wait of 30 s, doubling per further failure up to 3600 s; during the wait the node refuses the correct key too (`approval_wait`). A holder of the bridge key can keep the user's approvals refused with one wrong key per hour at the maximum. Reproduced: after 6 wrong keys the correct key is refused 10 s later and accepted after the wait. The first version of this item said the lockout protects nothing because the key has 256 bits. That was wrong. The node is the only place that can test a guess, because the bridge key cannot read the verifier: an attacker computes candidate keys from candidate passphrases (PBKDF2 per guess, public salt and iteration count from `approve_params`) and submits them to the node. The wait is what limits that passphrase guessing to about 12 tries and then one per hour. Removing it would make passphrase strength the only protection against an online guesser. The cost is the denial of service above, which `docs/design/2026-11-03-node-side-approval.md` already weighed (a wait, not a permanent lock). Recovery today is waiting up to 1 h; `rb-node approve-key set` does not clear `approve_fail.json`. Not built, available if wanted: a console-only `rb-node approve-key reset-wait` that deletes the failure file (terminal required, like `clear`).
- **A2, design observation, low; decision: accept, no change.** `approval_key` is a fixed capability bound to no request field, so a copy of it authorizes any later `job_submit` or `job_cancel` to that node until the passphrase is changed. Where a copy can come from: hub process memory during an approval, a log (none writes it; the node audit drops it), or the node itself, which receives it in every request. A per-request HMAC does not help against the first and third. The attacker who reads hub memory also reads whatever the HMAC would be keyed with, and the node already holds the verifier, so a compromised node gains nothing it lacks. The remaining gain is against capture on the wire or in a log, which SSH and the audit filter already cover. Making the node check an HMAC would also change the SEC-01 storage model (the node would store a value that can authorize). Cost of the change exceeds the gain; revisit if approval requests ever travel over a channel other than the bridge SSH session. Mitigation that exists: changing the passphrase (`approve-key set`) invalidates every copy.
- **A3, none.** Verifier comparison uses `hmac.compare_digest`; the format check rejects non-hex and upper case; the verifier is `sha256(key)`, so a stolen verifier does not give the key; the hub refuses node-supplied iteration counts below 100000.

## Not covered

`remote.py` command parsing and `authorized_keys` options, `harness.py` routing, `spawn.py` lock takeover, `webaccess.py`, the `/rb/approve` route (browser-side request forgery and DNS rebinding), prompt injection through node message bodies. These are the next audit pass.
