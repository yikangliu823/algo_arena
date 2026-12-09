"""M-49 rehearsal: seconds from the end of the game to each first AI report, against a limit (default 180 s).

    python3 verify/rehearsal/report_latency.py <research CSV zip> <reports zip> [--limit 180]

Reads sessions.csv and participants.csv from the session's "Download CSV (zip)" and provenance.csv from "Download
all reports (zip)". The first version of each report counts (M-25: later versions are regenerations). A participant
or class report with no ready version is listed as missing and fails. Exit 0 only if the export is one session marked
as a rehearsal and every report is ready within the limit.

Author: Yikang (Richard) Liu, M.S. Candidate in Computer Science, Khoury College of Computer Sciences,
    Northeastern University
Version: 1.0
Created: December 9, 2026 · San Francisco, California, USA

License: This project is licensed under the MIT License — see LICENSE.md for details.
Copyright © 2026 Yikang (Richard) Liu.
"""
import csv, io, sys, zipfile
from datetime import datetime


def read_csv(zip_path, name):
    with zipfile.ZipFile(zip_path) as z:
        return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))))


def first_reports(provenance):
    first = {}
    for r in provenance:
        key = ("class", "") if r["kind"] == "class" else ("personal", r["pid"])
        if key not in first or int(r["version"]) < int(first[key]["version"]):
            first[key] = r
    return first


def main():
    csv_zip, reports_zip = sys.argv[1], sys.argv[2]
    limit_s = float(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 180.0
    sessions = read_csv(csv_zip, "sessions.csv")
    if len(sessions) != 1:
        sys.exit(f"Expected one session in {csv_zip}, found {len(sessions)}.")
    s = sessions[0]
    end_ms = int(s["end_ms"])
    pids = [p["pid"] for p in read_csv(csv_zip, "participants.csv")]
    first = first_reports(read_csv(reports_zip, "provenance.csv"))

    print(f"session {s['session_id']}  is_rehearsal={s['is_rehearsal']}  scoring_version={s['scoring_version']}  "
          f"participants={len(pids)}  limit={limit_s:.0f} s")
    failed = s["is_rehearsal"] != "true"
    if failed:
        print("FAIL the session is not marked as a rehearsal")
    for key in [("personal", pid) for pid in pids] + [("class", "")]:
        label = key[1] or "class report"
        r = first.get(key)
        if r is None or not r["generated_at"]:
            print(f"FAIL {label}: no ready report")
            failed = True
            continue
        latency_s = datetime.fromisoformat(r["generated_at"].replace("Z", "+00:00")).timestamp() - end_ms / 1000
        ok = latency_s <= limit_s
        failed |= not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}: {latency_s:.1f} s ({r['model']})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
