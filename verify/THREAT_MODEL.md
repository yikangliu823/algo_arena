# STRIDE threat model, AlgoArena route B

Data flows: Northeastern email-link or Google sign-in; room document (host writes, its host and current members
read; per-player data in host-only priv/board and per-player me/{uid}, v1.2); room codes (codes/{CODE}); answers (players create); pub records
(players write, their host reads); report deliveries (host writes, recipient reads); `coach` function (signed-in
callers; Anthropic API with a server-held key). The host is trusted; players and anyone with a Google account are not.

| # | STRIDE | Threat | Control | Test | Status |
|---|---|---|---|---|---|
| S1 | Spoofing | Answer as another student | rules: `d.uid == auth.uid` and id prefix | rules.test "another user"; properties.test (writerIsAuthor, idMatches) | emulator PASS (round 2) |
| S2 | Spoofing | Act as host (write the room) | rules: room write only by `hostId` | rules.test "only the host writes its room" | emulator PASS (round 2) |
| T1 | Tampering | Choose one's own answer time | rules: `srv == request.time` | rules.test "client-chosen timestamp"; properties.test (serverTime) | emulator PASS (round 2) |
| T2 | Tampering | Answer during reading or after the deadline | rules: answer window from server times | rules.test reading/deadline; properties.test (window) | emulator PASS (round 2) |
| T3 | Tampering | Change an answer after time is up, or rewrite the history of changes | rules: every selection is a create-only document inside the answer window; change n needs change n - 1 | rules.test "never overwritten", "change ... inside the window", "after the deadline"; properties.test (exists) | emulator PASS (2026-11-04) |
| T4 | Tampering | Reset one's AI quota | aiQuota closed to clients (default deny) | rules.test "AI quota counters... closed" | emulator PASS (round 2) |
| T5 | Tampering | Forge eligibility for AI calls | eligibility from the host's session record | functions unit "forged player record" | sandbox PASS |
| R1 | Repudiation | Dispute a recorded time or score | server timestamps; per-question logs; host events | export semantics | residual: host can edit own logs (host trusted) |
| I1 | Info disclosure | Read other players' answers | rules: author or host only | rules.test "readable by the host and their author" | emulator PASS (round 2) |
| I2 | Info disclosure | Read another player's pub record or report | rules: owner or named host; report id ends with recipient uid | rules.test pub, report deliveries | emulator PASS (round 2) |
| I3 | Info disclosure | Names or emails sent to the AI provider | prompts built from totals and per-question data | browser mock check; grounding.mjs on real reports | mock only; real NOT RUN |
| I4 | Info disclosure | Prompt or reply text in logs | aiLog stores sizes and hashes only | functions unit "call log" | sandbox PASS |
| D1 | Denial of service | Flood answers | create-only, at most 21 selections per question, only inside the window | rules.test "within 20 changes" | emulator PASS (2026-11-04) |
| D2 | Denial of service | Flood one's own pub record | none beyond Firestore limits | none | residual risk |
| D3 | Denial of service / cost | Drain the AI budget | host allowlist, per-session and daily caps, maxInstances 5, max_tokens | functions unit tests; reconcile.mjs | unit sandbox PASS; ledgers NOT RUN |
| E1 | Elevation | Become admin or AI host | meta/* write only by admins | rules.test "only admins can change the AI host list or the admin list" | emulator PASS (round 2) |
| T6 | Tampering | Replace or delete an uploaded question image | storage.rules: create only, `resource == null`; no update or delete | storage.test "cannot be overwritten or deleted" | emulator PASS (2026-11-04) |
| I5 | Info disclosure | Read an uploaded file without being in the game | none by design: files are public by link (random id, no listing) | storage.test "anyone may read", "nobody may list" | accepted: course material only |
| D4 | Denial of service / cost | Fill the bucket | storage.rules: approved hosts only, 20 MB per file, fixed types | storage.test (non-host, size, type) | emulator PASS (2026-11-04); no per-host total cap |
| I6 | Info disclosure | A signed-in student reads other players' uids, choices and times from the room, or lists rooms | v1.2: the room holds no per-player data; full board in `priv/board` (host only), own score in `me/{uid}`; rooms and codes cannot be listed; reading a room needs membership of its current session | rules.test "readable by its host and current members only", "full board is host-only", "codes cannot be listed" | emulator PASS (2026-12-08) |
| S3 | Spoofing | Join a game without being on the class roster | membership needs the room's current code and sid while the game is open; no allowlist | rules.test "joining needs the room's current code and sid" | accepted deviation from M-02 (owner, 2026-12-08): the host checks the roster in the lobby |
| T7 | Tampering | Change the questions or answer key of a played session after the fact | rules: `profile/sessions/{sid}/content/*` is write-once (identical rewrite only), even for its owner; scoring version recorded per session | rules.test "question snapshot is write-once"; e2e write-once check | emulator PASS (2026-12-08) |
| T8 | Tampering | Formula injection when a researcher opens a CSV export in a spreadsheet | cells starting with =, +, -, @, tab or CR get an apostrophe (plain numbers kept) | e2e CSV guard check | mock PASS (2026-12-08) |
| T9 | Tampering | A `javascript:` or http link in an imported question or library file | imports and the editor require https; non-http(s) references render as text; library files with any non-https item are refused whole | e2e import and library checks | mock PASS (2026-12-08) |
| I7 | Info disclosure | Display names leave the host's machine in the reports ZIP | ZIP files and headings use pseudonymous ids; provenance has no names | e2e "reports zip contains no display name" | mock PASS (2026-12-08) |
| E2 | Elevation / cost | Use `coach` as a general model proxy | v1.2: every call must name a report kind; the reply is held to that kind's server-side schema | functions unit "a request without a report kind is refused"; functions emulator | unit and emulator PASS (2026-12-08) |
| D5 | Denial of service / integrity | Recommend an unvetted link in an AI report | candidates only from `meta/lib`; links in model text shown as plain text; no zero-match or fallback candidates | e2e library and report-link checks | mock PASS (2026-12-08) |
