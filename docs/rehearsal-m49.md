# M-49 deployment rehearsal: checklist and record sheet

Requirement M-49: rehearse on the public URL with up to 12 synthetic student sessions and record whether each AI
report is available within 180 s. Run it on the live site (https://yikangliu823.github.io/algo_arena/, release v1.2,
main 51832b3) before the class test on Friday 2026-12-11. The rehearsal also exercises the v1.2 changes that were only
tested on emulators and mocks: room privacy, joining by code, the `coach` report kind, report versions, per-participant
events and export schema 6.

## Pass criteria

1. Every test student signs in, joins and sees all four questions.
2. All four questions are played to "Show final results" (not "End game").
3. Every personal report and the class report is ready within 180 s of the game's end:
   `verify/rehearsal/report_latency.py` exits 0.
4. The export checks in step G pass.
5. No answer, event or report is lost. Problems that are known limitations (listed at the end) are recorded, not
   counted as failures.

## Before the day

- [ ] Accounts: one host account (the owner's admin account) and up to 12 student accounts. Use Northeastern email
      links where possible (they test the real route) and Google accounts for the rest. Give test accounts display
      names such as "Test 01" to "Test 12"; no real names.
- [ ] Devices: one account per browser profile or device. Incognito windows of one Chrome share one sign-in, so use
      separate Chrome profiles, different browsers or phones. Include at least one iPhone in Safari.
- [ ] Question set: the real QHoot_Game.json if it is ready (imported through Import JSON), otherwise a four-question
      rehearsal set. Note which in the record sheet.
- [ ] Resource library: note the library version and fingerprint shown in the Learning resources tab.
- [ ] People: a host operator, a recorder with a clock showing seconds, and student operators (one person can drive
      several devices).
- [ ] Cost: about 13 AI calls (12 personal reports and one class report). M7 measured about $0.007 per report, so
      roughly $0.10. The host allowance per session is 2 x participants + 1 = 25 calls.

## Procedure

### A. Sign-in (30 minutes before)
- [ ] A1. Each student signs in. Record the route (email link or Google) and any problem. The first sign-in email may
      land in Junk Email.
- [ ] A2. The join tile shows the "Study information" link; it opens the study information document in a new tab.
- [ ] A3. A signed-out browser sees only the sign-in screen.

### B. Launch
- [ ] B1. If importing: the import accepts all four questions, keeps the G1 to G4 labels, goals, explanations, option
      feedback and https links, and refuses the file with a named question if anything is wrong.
- [ ] B2. On the launch screen set answer time 25 s and reading time 5 s (M-16), and tick "Rehearsal or test
      session".
- [ ] B3. Create room. Record the room code and the time.

### C. Join and lobby
- [ ] C1. Students S01 to S11 enter the room code, accept the notice and join. (S12 joins late, step D.) Type the
      code after the home screen has finished loading: a code typed earlier is cleared (known issue).
- [ ] C2. Each lobby shows the room code and the student's name. (It does not show the set title, which M-15 asks
      for; record it as a gap.)
- [ ] C3. The host's lobby count matches the number of students who joined.
- [ ] C4. One student first enters a wrong code: the page says "No open game uses code ... Check the code on the
      screen."

### D. Play four questions
For every question:
- [ ] The question and options show with answering locked for 5 s, then a 25 s countdown, the same on every device.
- [ ] After the countdown, a tap does not change the answer.
- [ ] The host clicks Reveal answer. Students see the correct answer marked with text or an icon, not only colour,
      and the explanation. The host waits 20 s (timed by hand), then clicks Next question.

Planned student behaviour (it covers the M-30 example):

| Slot | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| S01 | correct, fast | correct | correct | correct |
| S02 | wrong, then changes to correct | wrong, then correct | any | any |
| S03 | correct, then changes to wrong | wrong, then wrong again | any | any |
| S04 | no answer (lets time run out) | any | no answer | any |
| S05 | any | any | reloads the page while answering, then answers | any |
| S06 | any | opens a reference link on the reveal screen, returns | any | any |
| S07 to S11 | any | any | any | any |
| S12 | not joined | joins during Q2 (late admission, record as a deviation) | any | any |

Host actions:
- [ ] D1. On Q2, double-click Next question: the game moves forward one question only.
- [ ] D2. On Q3, the host's dashboard shows the answer count and "final-answer accuracy" with its denominator.
- [ ] D3. After Q4's reveal, click Show final results. Record the time to the second: this is the end time.

### E. Reports (start the clock at the end time)
- [ ] E1. Each student's end screen shows the results; Review answers lists all four questions with the final
      answer, correct answer, explanation and option feedback.
- [ ] E2. Each student records the clock time when "Your learning report" shows the report (not "generating").
- [ ] E3. The report sits under the caution sentence "AI advice can be wrong. You may ask course staff about
      feedback." Every link in it is from the curated library.
- [ ] E4. Host: the session dashboard shows "AI reports ready n / n"; View class report opens.
- [ ] E5. A report that fails shows a failure message, not a blank report or a spinner that never ends. Retry it
      with "Generate missing or failed reports" and record it.

### F. Persistence
- [ ] F1. One student signs out, signs in again and opens the report from My live reports: the same report shows,
      not a new one.

### G. Exports (host, session dashboard)
- [ ] G1. Download CSV (zip), Download JSON and Download all reports (zip). Keep them outside the public repository.
- [ ] G2. Run:
      `python3 verify/rehearsal/report_latency.py <CSV zip> <reports zip>`
      and copy its output into the record sheet.
- [ ] G3. sessions.csv: `is_rehearsal` is true and `scoring_version` is qhoot-score-v1.
- [ ] G4. questions.csv: four rows with source_label, goal, explanation, feedback_a to feedback_d and references.
- [ ] G5. submissions.csv: S02 and S03 have two rows on Q1, with `is_final_answer` true only on the second.
      exposures.csv and the derived tables match the M-30 example for S01 to S04 and S12.
- [ ] G6. events.csv has events for every student, including S05's reconnect and S06's reference_opened.
- [ ] G7. The reports ZIP: open every file; no display name appears in a file name or inside a file.

## Record sheet

### Session
| Field | Value |
|---|---|
| Date and recorder | |
| Site build (main commit) | 51832b3 |
| Question set and source (QHoot_Game.json or rehearsal set) | |
| Library version and fingerprint | |
| Answer time / reading time | 25 s / 5 s |
| Rehearsal box ticked | |
| Room code | |
| Session id (from the export) | |
| Game start time | |
| End time (Show final results) | |

### Accounts
| Slot | Sign-in route | Device and browser | Signed in | Joined | Name in lobby | Notes |
|---|---|---|---|---|---|---|
| S01 | | | | | | |
| S02 | | | | | | |
| S03 | | | | | | |
| S04 | | | | | | |
| S05 | | | | | | |
| S06 | | | | | | |
| S07 | | | | | | |
| S08 | | | | | | |
| S09 | | | | | | |
| S10 | | | | | | |
| S11 | | | | | | |
| S12 | | | | | | |

### Questions
| Q | Locked 5 s | Countdown 25 s, same on all devices | Late tap refused | Reveal and explanation | Host answer count | Problems |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |

### Planned behaviour
| Slot | Plan | Observed | As expected |
|---|---|---|---|
| S02 | Q1 wrong then correct | | |
| S03 | Q1 correct then wrong | | |
| S04 | Q1 and Q3 no answer | | |
| S05 | Q3 reload while answering | | |
| S06 | Q2 reference link | | |
| S12 | joins during Q2 | | |
| Host | Q2 double-click Next | | |

### Reports
| Slot | Pid (from export) | Seen on device at | Seconds after end (script) | Within 180 s | Notes |
|---|---|---|---|---|---|
| S01 | | | | | |
| S02 | | | | | |
| S03 | | | | | |
| S04 | | | | | |
| S05 | | | | | |
| S06 | | | | | |
| S07 | | | | | |
| S08 | | | | | |
| S09 | | | | | |
| S10 | | | | | |
| S11 | | | | | |
| S12 | | | | | |
| Class report | - | | | | |

Script output (G2):

```
```

### Export checks
| Check | Result | Notes |
|---|---|---|
| G3 rehearsal flag and scoring version | | |
| G4 question snapshot | | |
| G5 submissions and M-30 example | | |
| G6 events | | |
| G7 no names in reports ZIP | | |

### Issues
| Time | Slot or host | What happened | Severity | Follow-up |
|---|---|---|---|---|
| | | | | |

## Known limitations (record, do not count as failures)

- M-17: after a student changes an answer the screen says "Answer saved." before the database confirms it, and after a
  reload the page knows the student answered but not which option. The record in the database is correct.
- A room code typed while the home screen is still loading is cleared when the screen refreshes.
- Joining needs only the room code (no roster check in the app); the host checks the roster in the lobby.
