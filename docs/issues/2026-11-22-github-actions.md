# GitHub actions proposed on 2026-11-22 (refreshed on 2026-12-02)

> **Refreshed 2026-12-02 at `main` 21a3f1c** (after PRs 86, 87 and 88). The drafts were written on 2026-11-22 at 752d5a3. Below, each action says whether it was applied, replaced or is still open, and what was re-checked now. A re-check read the repository and the GitHub issue list only; no node was contacted.

Drafts from the status review `docs/issues/2026-11-22-status.md` §4. A session applies a draft with `gh issue edit N --body-file ...` or `gh issue comment N --body-file ...`, after the user's go-ahead for that action. No closure and no branch deletion is proposed.

## State of each action on 2026-12-02

| Issue | Action | State | Re-checked on 2026-12-02 |
|---|---|---|---|
| #69 | edit body | **Replaced.** PR 87 fixed case and two-line splits; the user had the issue closed with a comment listing the remaining limits. Draft removed. | #69 is closed. |
| #21 | edit body | **Applied in part.** The body was updated on 2026-12-02 from the live body, not from this draft: links to the status file and the audit documents, the B3 row 7 state, #83, #89, the closed list. Draft removed. | #21 body read back. |
| #89 | new issue | **Opened 2026-12-02** (not in the 2026-11-22 drafts): audit gaps no issue tracked. | #89 exists. |
| #8 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/8#issuecomment-7367944502), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | Hub ledger: the first job is still `queued`, no `job_finished` record. |
| #11 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/11#issuecomment-7367945091), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | Six `<to fill>` markers still at the lines named. |
| #13 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/13#issuecomment-7368053549), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | Not re-checked. |
| #20 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/20#issuecomment-7368054192), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | `CONTRIBUTING.md` line 12 unchanged; the remote lists one branch, `main`. |
| #25 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/25#issuecomment-7368054801), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | Only the claim that `rb_host/client.py` passes no `StrictHostKeyChecking` or `UserKnownHostsFile`. |
| #64 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/64#issuecomment-7368055626), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | `vault-export/CHECKSUMS.txt` still dated 2026-11-02. |
| #67 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/67#issuecomment-7368056324), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | `ERROR_CODE` (`rb_host/share.py` line 30) and `CODE` (`rb_host/sync.py` line 29) as described. |
| #71 | edit body | **Applied 2026-12-03** (body replaced; a re-check line names what was and was not re-checked). The issue stays open. | Not re-checked. `docs/HANDOFF.md` has gained the 2026-12-02 section since the draft; the draft sentence about it was not compared with the new text. |
| #72 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/72#issuecomment-7368056858), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | Not re-checked; PR 87 changed none of the files it names. |
| #73 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/73#issuecomment-7368057456), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | `_pdf_text` still runs `pdftotext` with a 30 second timeout. |
| #80 | comment | **Applied 2026-12-03** as [a comment](https://github.com/Raon1123/research-bridge/issues/80#issuecomment-7368058099), with a re-check line added where the claim was re-checked (see the last column of the 2026-12-02 check). The issue stays open. | `rb_node/sessions.py` still sets one `truncated` flag. |

All drafts below were applied on 2026-12-03 with the user's go-ahead (#8 and #11 first, then the other nine). The drafts below are kept as the text as written on 2026-11-22; the posted comments carry the re-check lines of 2026-12-03 in addition. No issue was closed by these actions.

## edit body: issue #71

````markdown
<!-- Public repository. Placeholders only; no withheld content or message bodies. -->

Checked on 2026-11-22 at 752d5a3.

Tests (no decision needed):
- `_hcfg`, `_sha` and the `_isolated` fixture are copied across two to three test files each (`_hcfg` in 2, `_sha` in 2, `_isolated` in 3); three unused locals (`test_host_tools.py`, `test_configure.py`, `test_setup.py`; `ruff check --select F841`).
- Test names and one comment still say "laptop" for hub code (`tests/test_board.py`, `tests/test_harness.py`); one name is cited by the unified-board design.
- `tests/test_service.py` reads its expected unit text from §6.10 of the sync design; note that in the design.

Documents:
- `docs/HANDOFF.md` states the B3 outcome several times and keeps the superseded "Node state" section; rewrite when B3 row 7 closes.
- `docs/design/2026-11-10-setup-and-diagnosis.md` writes the agent order and the host-key rule five times each (count not rechecked on 2026-11-22).
- `docs/projects/trm.md` §9 checks and the "Before B2" boxes of `docs/provisioning.md` were never run or ticked.
- Notes about removed scripts remain in the hub manual and in HANDOFF.

Repository (each needs the user's go-ahead):
- `uv.lock` is in `.gitignore` although uv manages the environment (audit U8).
- ~~Label `host` is described as "Laptop side (rb_host)" (audit U10).~~ Done on 2026-11-17: the label reads "Hub side (rb_host)".
- Postmortem item ids PM-01… repeat across files; rename to per-file prefixes or keep per-document numbering (audit U11). #11 fills its postmortem after this is decided.

- [x] I checked that this issue contains placeholders only and no withheld or server content.
````

## comment: issue #8

````markdown
Checked against main at 752d5a3 on 2026-11-22. B2 and rows 1 to 6, 8 and 9 of the B3 live run are recorded as PASS in `docs/provisioning.md` §Results, and the postmortem `docs/postmortems/2026-11-10-first-live-run.md` exists. The only open item is B3 row 7: the `job_finished` event of the first approved job. On 2026-11-22 the job's last ledger state is still `queued` (since 2026-11-10), the sync timer's last pass stored no new item, and neither of the two undelivered events in the hub store is that event. On 2026-12-02 the hub ledger still showed the job as `queued` and held no `job_finished` record (read from the hub only). When it arrives, row 7 and section 5 of the postmortem are updated and this issue can be closed. All three boxes above can be ticked; none of them names B3 row 7, which keeps this issue open until it is recorded.
````

## comment: issue #11

````markdown
Checked against main at 752d5a3 on 2026-11-22. Still open: `docs/postmortems/2026-10-27-sdd-build.md` has six `<to fill>` markers (lines 124, 137, 149, 161, 167, 176), its status is `draft, unaudited`, and it has no `Audit:` lines. The path `docs/history/sdd-2026-10-27/task-11-report.md` in the description is outdated: the file is now `docs/99_Archive/sdd-2026-10-27/task-11-report.md` and is still the stale round-1 report (PM-10 of the postmortem). The renaming of repeated item ids is tracked in #71; filling this file after that decision avoids renumbering twice.
````

## comment: issue #13

````markdown
Checked against main at 752d5a3 on 2026-11-22. The repository part is done: `vault-export/dashboard/rb_board.py` and `vault-export/dashboard/server.py.board.patch` exist, and `tests/test_rb_board.py` pins loopback 200, non-loopback 403 and no connection on page load. The first checkbox can be ticked. Left: apply the patch on the laptop, restart 8765 and do the live check (loopback 200, LAN 403); this deploy is tracked with the other vault-export files in #64. Close as not planned if the laptop dashboard is no longer used for the bridge.
````

## comment: issue #20

````markdown
Checked against main at 752d5a3 on 2026-11-22. The branch `research-bridge/impl` no longer exists on GitHub (`git ls-remote --heads origin` and the branches API list only `main`). Left: (1) remove its old worktree on the laptop if it is still there, then drop its row from `docs/CONTRIBUTING.md` (line 12); (2) decide branch protection for `main`, which is not protected now. The merge settings (merge commits only, branch deleted after merge) match `docs/CONTRIBUTING.md` §1.
````

## comment: issue #25

````markdown
Checked against main at 752d5a3 on 2026-11-22. Unchanged: `rb_host/client.py` passes no `StrictHostKeyChecking` or `UserKnownHostsFile`, `host.json` stores no host key fingerprint, and there is no request authenticator, sequence number or approval spec hash. Correction to item 4: the `from=` restriction is now documented (`docs/manual/node-setup.md`, the `authorized_keys` lines) and checked by `rb-node doctor`; key rotation, revocation and the passphrase or agent policy are still not documented. Documenting rotation and revocation in `docs/manual/` needs no design decision; the rest waits for the decisions listed above.
````

## comment: issue #64

````markdown
Checked against main at 752d5a3 on 2026-11-22. In the repository, `vault-export/dashboard/rb_pending.py` has the Host and Origin check and `vault-export/dashboard/server.py.patch` passes the Host header; `vault-export/CHECKSUMS.txt` is still dated 2026-11-02. Whether the running laptop dashboard has the check cannot be seen from the hub. Issues #13, #18 and #19 are still open. The decision needed: does the laptop 8765 dashboard stay in use for the bridge? If yes, a session regenerates `CHECKSUMS.txt`, `server.py.board.patch` and the README text and fixes the job refusal text in `rb_pending.py` (audit item U6), and the user copies the files and restarts 8765. If no, this issue closes together with #13, #18 and #19 as not planned.
````

## comment: issue #67

````markdown
Checked against main at 752d5a3 on 2026-11-22. All eight items are still open. Suggestion: split item 2 into its own defect: `share.ERROR_CODE` in `rb_host/share.py` (line 30) allows no digit while `CODE` in `rb_host/sync.py` (line 29) does, so a status code containing a digit is shown as `bad_error_code` on `/status`. Items 1 (no read timeout in `NodeClient.call`) and 3 (`Active now` ignores the node's `now`) change behaviour and need a test each; the other items can stay in this list.
````

## comment: issue #72

````markdown
Checked against main at 752d5a3 on 2026-11-22. All three items are still open in the code. (1) The hub provenance record written by `store_incoming` (`rb_host/store.py`) does not keep the node's `withheld_lines` and `withheld_attachments`. (2) `Node.__init__` in `rb_node/remote.py` writes the unparseable-source audit entry on every connection. (3) The Windows path limit no longer applies to the hub (Linux since 2026-11-05), but `Mailbox.sanitize` in `rb_node/mailbox.py` has no length cap; a local test with a very long attachment name should show whether Linux has the same problem. Suggest splitting (3) from (1) and (2) after that test.
````

## comment: issue #73

````markdown
Checked against main at 752d5a3 on 2026-11-22 and again at 21a3f1c on 2026-12-02 (`_pdf_text` unchanged). #26 is closed, so that part of the body is done. SEC-06 is still open: `_pdf_text` in `rb_node/withheld.py` runs `pdftotext` on node-supplied PDFs, on the hub as well as on the node, with a 30 second timeout and no other confinement; the manuals say only that `pdftotext` is needed. SEC-05 still needs the node owner to confirm that the project's config loader reads data only; the repository cannot show that. For SEC-06 the user chooses between a manual note to keep poppler-utils updated, an optional setting that quarantines PDFs without parsing them, or both. PR 87 changed `rb_node/withheld.py` (the normalization for #69, now closed) but not `_pdf_text`; this item is separate.
````

## comment: issue #80

````markdown
Checked against main at 752d5a3 on 2026-11-22 and again at 21a3f1c on 2026-12-02 (still one `truncated` flag). The question about 77 files giving 13 listed and 7 outside sessions is answered by the multi-pass rule in `docs/design/2026-11-11-node-sessions.md` §10, and `truncated` cleared on later passes. What remains is the code change: the answer sets one boolean `truncated` for five bounds (`rb_node/sessions.py`, around lines 417 to 475), and neither `rb_host/sessions.py`, `/status` nor `rb-node doctor` can say which bound was hit. Proposed scope: an additive field naming the bound (for example `truncated_by`), checked on the hub like the other keys and accepted when an older node leaves it out, shown by `rb-node doctor` and `/status`, with tests. The bounds themselves stay unless a node keeps hitting one.
````

