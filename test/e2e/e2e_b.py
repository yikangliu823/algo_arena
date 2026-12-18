"""Route B (Firebase) end-to-end test with Playwright.

Host H and players A (clock +3 s) and B (clock -5 s) run in three iframes, on the mock Firebase SDK whose server
clock is the harness page's clock. The script serves test/e2e over HTTP, then drives sign-in, a three-question
room, the AI learning reports through coach-core.js, the research export and sign-out. It prints PASS or FAIL per
check and exits with status 1 if any check fails.

Author: Yikang (Richard) Liu, M.S. Candidate in Computer Science, Khoury College of Computer Sciences,
    Northeastern University
Version: 1.0
Created: October 29, 2026 · San Francisco, California, USA

License: This project is licensed under the MIT License — see LICENSE.md for details.
Copyright © 2026 Yikang (Richard) Liu.
"""
import json, math, os, re, sys, http.server, threading, functools, zipfile
from playwright.sync_api import sync_playwright

from pathlib import Path
ROOT = str(Path(__file__).resolve().parent); PORT = 8781
BANK = json.load(open(Path(ROOT).parent.parent / "data" / "bank.json"))
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
bank = lambda i: {k: v for k, v in BANK[i - 1].items() if k != "_id"}
Q = [bank(1), bank(2), bank(3)]
Q[2]["refs"] = [{"kind": "url", "title": "CLRS 4e, Section 2.1", "url": "https://example.org/clrs-2-1", "text": "", "asset": "", "ctype": ""}]
C = [q["correct"] for q in Q]
SEED = {"meta/admins": {"uids": ["H"]},
        "data/users/H/profile": {"displayName": "Host", "salt": "s" * 24, "createdAt": 1},
        "data/users/A/profile": {"displayName": "Alice", "salt": "a", "createdAt": 1},
        "data/users/B/profile": {"displayName": "Bob", "salt": "b", "createdAt": 1},
        "data/users/H/profile/sets/set1": {"title": "Pilot set", "count": 3, "updatedAt": 2},
        "data/users/H/profile/sets/set2": {"title": "AI drafts", "count": 0, "updatedAt": 1}}
for k, q in enumerate(Q):
    SEED[f"data/users/H/profile/sets/set1/q/q{k + 1}"] = {**q, "order": k}
SEED["bank/bk1"] = {**bank(4), "order": 0}
SEED["bank/bk2"] = {**bank(5), "order": 1}
SEED["meta/bank"] = {"count": 2, "source": "seed"}
# The resource library: reports link only to these. An http link and an item with no matching tag are never offered.
SEED["meta/lib"] = {"items": [
    {"id": "r-ins", "title": "Insertion sort, visualized", "url": "https://www.youtube.com/watch?v=insertion", "tags": "insertion-sort running time worst-case"},
    {"id": "r-http", "title": "Plain-http page", "url": "http://example.org/insertion", "tags": "insertion-sort running time"},
    {"id": "r-graph", "title": "Dijkstra's algorithm", "url": "https://www.youtube.com/watch?v=dijkstra", "tags": "dijkstra shortest-path"}], "updatedAt": 1}

with sync_playwright() as pw:
    browser = pw.chromium.launch(); page = browser.new_page(viewport={"width": 1800, "height": 950})
    cons = []; page.on("console", lambda m: m.type in ("error", "warning") and cons.append(m.text))
    page.goto(f"http://127.0.0.1:{PORT}/harness-b.html")
    page.evaluate("(seed) => { for (const [k, v] of Object.entries(seed)) __FB.docs.set(k, v); __FB.names = {H: 'Host User', A: 'Alice A', B: 'Bob B'}; }", SEED)
    page.evaluate("() => { __FB.addFrame('host', 'H', 0); __FB.addFrame('pA', 'A', 3000); __FB.addFrame('pB', 'B', -5000); }")
    sleep = lambda s: page.wait_for_timeout(int(s * 1000))

    def frame_for(uid):
        for _ in range(100):
            for f in page.frames:
                if f"u={uid}&" in f.url:
                    return f
            sleep(0.05)
        raise AssertionError(uid)
    H, A, B = frame_for("H"), frame_for("A"), frame_for("B")
    get = lambda p: page.evaluate("(p) => __FB.get(p)", p)
    ms = lambda v: v["__ts"] if isinstance(v, dict) and "__ts" in v else v

    def wait_status(st, timeout=12):
        for _ in range(int(timeout * 20)):
            r = get("rooms/H")
            if r and r.get("status") == st:
                return r
            sleep(0.05)
        raise AssertionError(f"room never reached {st}")

    def wait_answers(sid, n, q, timeout=8):
        for _ in range(int(timeout * 20)):
            got = page.evaluate("([sid, q]) => [...__FB.docs.keys()].filter((k) => k.startsWith('rooms/H/answers/') && k.endsWith('_' + sid + '_' + q)).length", [sid, q])
            if got >= n:
                return
            sleep(0.05)
        raise AssertionError("answers not stored")

    def direct_answer(F, q, srv_server=True):
        return F.evaluate("""async ([q, srvServer]) => { const p = S.play; try {
            await DB.doc(`rooms/${p.hostId}/answers/${S.uid}_${p.sid}_${q}`).set({ uid: S.uid, sid: p.sid, q, ct: "forged", srv: srvServer ? DB.serverTime() : Date.now() });
            return "accepted"; } catch (e) { return e.code; } }""", [q, srv_server])

    def page_width_at(name, width):
        """Narrows iframe `name` to `width` px for one measurement; returns its page's [scrollWidth, clientWidth]."""
        return page.evaluate("""async ([n, w]) => { const f = document.querySelector(`iframe[name="${n}"]`); f.style.width = w + "px";
            await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
            const de = f.contentDocument.documentElement; const dims = [de.scrollWidth, de.clientWidth]; f.style.width = ""; return dims; }""", [name, width])

    # Sign-in: the Northeastern email field comes first; Google is behind "Other sign-in options".
    for F in (H, A, B):
        F.wait_for_selector("#neu", timeout=8000)
    check("signed-out users see the Northeastern email field and no Google button until they ask for other options",
          H.get_attribute("#neu", "placeholder") == "yourname@northeastern.edu" and H.query_selector('[data-act="signIn"]') is None)
    for F in (H, A, B):
        F.click('[data-act="gateOthers"]'); F.wait_for_selector('[data-act="signIn"]', timeout=4000)
    check("other sign-in options offer 'Sign in with Google'", "Sign in with Google" in H.inner_text('[data-act="signIn"]'))
    page.evaluate("() => { __FB.popupBlocked = true; }")
    H.click('[data-act="signIn"]')
    H.wait_for_selector(".toast", timeout=4000)
    check("a blocked popup explains how to sign in instead of redirecting", "Pop-ups are blocked" in H.inner_text(".toast") and "signIn" in H.inner_html("body"), H.inner_text(".toast"))
    page.evaluate("() => { __FB.popupBlocked = false; }")
    H.wait_for_selector('[data-act="signIn"]:not([disabled])', timeout=4000)
    for F in (H, A, B):
        F.click('[data-act="signIn"]')
    H.wait_for_selector('[data-act="launch"][data-id="set1"]', timeout=10000)
    A.wait_for_selector("#code", timeout=10000); B.wait_for_selector("#code", timeout=10000)
    if os.environ.get("E2E_SHOTS"):
        A.locator(".tile.join").screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "join-tile.png"))
    check("after sign-in the host reaches Home", True)
    sleep(1.0)
    offB = B.evaluate("() => DB.serverOffset()")
    check("B's server-clock offset estimate corrects its -5 s skew", 4500 <= offB <= 5500, str(offB))

    # Phone width (375 px, iPhone SE): scrollWidth above clientWidth means the page scrolls sideways. The seeded
    # name "Host" is short enough to hide a header overflow, so the header checks also use a long name.
    def host_width_with_name(display_name):
        name0 = H.evaluate("() => S.profile.displayName")
        H.evaluate("(n) => { S.profile.displayName = n; rerender(); }", display_name)
        dims = page_width_at("host", 375)
        H.evaluate("(n) => { S.profile.displayName = n; rerender(); }", name0)
        return dims
    LONG_NAME = "Maria Fernanda Gonzalez-Rodriguez"

    # Field grid alignment, measured with the host frame at a desktop width (1440 px): the last id is the field with a
    # hint line, and every field whose label starts on its grid row must have its input at the same height. Fails if no
    # other field shares the row, so the check cannot pass vacuously.
    def grid_inputs_aligned(ids):
        return page.evaluate("""async (ids) => { const f = document.querySelector('iframe[name="host"]'); f.style.width = "1440px";
            await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
            const r = ids.map((id) => { const i = f.contentDocument.getElementById(id);
              return [Math.round(i.closest("label").getBoundingClientRect().top), Math.round(i.getBoundingClientRect().top), id]; });
            f.style.width = ""; const h = r[r.length - 1]; const row = r.filter((x) => x[0] === h[0]);
            return { ok: row.length > 1 && row.every((x) => x[1] === h[1]), row }; }""", ids)
    dims = page_width_at("host", 375)
    check("at 375 px the signed-in home screen does not scroll sideways", dims[0] <= dims[1], str(dims))
    dims = host_width_with_name(LONG_NAME)
    check("at 375 px a long display name is cut short in the header instead of widening the page", dims[0] <= dims[1], str(dims))

    # Question image upload: the assets capability against the mock's mirror of storage.rules. Download links are
    # served locally so the image really loads without the network.
    PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360f8cf000002020101a2f4a0a70000000049454e44ae426082")
    page.route("https://firebasestorage.googleapis.com/**", lambda route: route.fulfill(status=200, content_type="image/png", body=PNG))
    H.click('[data-act="editSet"][data-id="set1"]'); H.wait_for_selector('[data-act="editQ"][data-i="0"]', timeout=6000)
    dims = host_width_with_name(LONG_NAME)
    check("at 375 px the set editor does not scroll sideways, even with a long display name", dims[0] <= dims[1], str(dims))
    H.click('[data-act="editQ"][data-i="0"]'); H.wait_for_selector("#q_img", state="attached", timeout=4000)
    al = grid_inputs_aligned(["q_topic", "q_sub", "q_diff", "q_src", "q_time"])
    check("in the question editor the Time limit input lines up with the inputs beside it, its hint below", al["ok"], str(al))
    H.set_input_files("#q_img", files=[{"name": "q1.png", "mimeType": "image/png", "buffer": PNG}])
    H.wait_for_selector('img[alt="Prompt image"]', timeout=6000)
    src = H.get_attribute('img[alt="Prompt image"]', "src")
    check("an approved host uploads a prompt image to Cloud Storage and sees it in the editor",
          src.startswith("https://firebasestorage.googleapis.com/v0/b/") and "assets%2FH%2F" in src, src)
    H.click('[data-act="saveQ"]'); sleep(0.6)
    img = (get("data/users/H/profile/sets/set1/q/q1") or {}).get("img", "")
    check("the saved question names the file as <uid>/<random id>, and the file exists",
          bool(re.match(r"^H/[0-9a-f-]{36}$", img)) and page.evaluate("(p) => __FB.blobs.has(p)", "assets/" + img), img)
    up = """async ([name, type, size]) => { const a = await claude.use("assets");
        return a.upload(new File([new Uint8Array(size)], name, { type })).then(() => "accepted", (e) => e.code); }"""
    check("a player who is not an approved host cannot upload", A.evaluate(up, ["x.png", "image/png", 10]) == "not_uploader")
    check("an SVG is refused as an unsupported type", H.evaluate(up, ["x.svg", "image/svg+xml", 10]) == "unsupported_type")
    check("a file over 20 MB is refused before upload", H.evaluate(up, ["big.mp4", "video/mp4", 20 * 1024 * 1024 + 1]) == "too_large")
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="launch"][data-id="set1"]', timeout=6000)

    # AI question drafts (v1.1): the form, the review list from a real runDraft result (qgen-fixture.json), accept,
    # edit and discard, the hosting block while drafts are pending, and the provenance an accepted draft carries.
    H.wait_for_function("() => S.canDraft === true", timeout=6000)
    check("an approved host may draft with AI and a player may not", A.evaluate("() => S.canDraft") is False)
    set2_docs = lambda sub: sorted((k, v) for k, v in page.evaluate("() => [...__FB.docs.entries()]") if k.startswith(f"data/users/H/profile/sets/set2/{sub}/"))
    H.click('[data-act="editSet"][data-id="set2"]'); H.wait_for_selector('[data-act="draftOpen"]', timeout=6000)
    H.click('[data-act="draftOpen"]'); H.wait_for_selector("#d_scope", timeout=4000)
    check("the draft form names the drafting and checking models and the daily limit",
          "written by Claude Sonnet 5.5 and checked by GPT-6.1 Terra." in H.inner_text(".dialog") and "up to 50 questions a day" in H.inner_text(".dialog"))
    check("before any draft, the daily limit number is bold", H.eval_on_selector_all(".dialog p.muted b", "els => els.map((e) => e.innerText)") == ["50"])
    groups = H.evaluate("() => [...document.querySelectorAll('#d_scope optgroup')].map((g) => [g.label, [...g.querySelectorAll('option')].map((o) => o.text)])")
    check("one list offers every module, each with an all-chapters choice and its CLRS 3rd edition chapters",
          [g[0] for g in groups] == ["Module 1: Foundations", "Module 2: Sorting and Order Statistics", "Module 3: Advanced Design and Analysis Techniques",
                                     "Module 4: Graph Algorithms", "Module 5: Selected Topics", "Module 6: NP-Completeness",
                                     "Module 7: Data Structures"]
          and groups[1][1] == ["Module 2 \u00b7 All chapters", "Module 2 \u00b7 Chapter 6: Heapsort", "Module 2 \u00b7 Chapter 7: Quicksort",
                               "Module 2 \u00b7 Chapter 8: Sorting in Linear Time", "Module 2 \u00b7 Chapter 9: Medians and Order Statistics"]
          and sum(len(g[1]) - 1 for g in groups) == 35, json.dumps(groups)[:300])
    H.select_option("#d_scope", "c6"); H.select_option("#d_count", "2")
    check("the draft button follows the count", H.inner_text("#d_go") == "Draft 2 questions", H.inner_text("#d_go"))
    H.fill("#d_focus", "heaps")
    page.evaluate("() => { __FB.draftFailNext = { code: 'quota_exceeded', message: 'The daily AI drafting limit (50 questions) leaves 0 for today.' }; }")
    H.click("#d_go"); H.wait_for_selector(".toast", timeout=6000)
    check("a quota refusal shows the function's message, not the storage-full one", "leaves 0 for today" in H.inner_text(".toast"), H.inner_text(".toast"))
    H.wait_for_selector("#d_go:not([disabled])", timeout=4000)
    H.click("#d_go"); H.wait_for_selector('[data-act="draftAccept"]', timeout=8000)
    sent = page.evaluate("() => __FB.draftCalls[__FB.draftCalls.length - 1].data")
    check("the page sends only the form's fields, never prompt text",
          sent == {"module": "Module 2 (Sorting and Order Statistics)", "count": 2, "setId": "set2", "focus": "heaps", "chapter": 6, "difficulty": "mixed", "subtype": None, "sourceText": ""}, json.dumps(sent))
    cards = H.eval_on_selector_all("[data-draft]", "els => els.map((e) => e.innerText)")
    check("drafts are listed with the checker's disagreement first, with its reasoning",
          len(cards) == 2 and "The checker chose B, not the marked A." in cards[0] and "Its reasoning" in cards[0], (cards or [""])[0][:160])
    check("the agreed draft carries its near-duplicate note", "The checker agrees." in cards[1] and "check it is not a repeat" in cards[1])
    audit = H.evaluate("""() => { const box = document.createElement("div"); box.className = "small";
        box.innerHTML = draftStatus({ verify: { status: "issues" }, question: { correct: 0 },
          auditIssues: [{ check: "explanation", note: "The lower bound is not argued." }, { check: "feedback_wrong", note: "Feedback A is wrong; it says n." }] });
        document.querySelector("[data-draft]").appendChild(box);
        const head = box.querySelector(".vstat"), ps = [...box.querySelectorAll(".audit > p")];
        const tops = [head, ...ps].map((e) => e.getBoundingClientRect());
        const r = { head: head.innerText, items: ps.map((p) => p.innerText),
          bold: ps.map((p) => p.firstElementChild.tagName === "B" && Number(getComputedStyle(p.firstElementChild).fontWeight) >= 700),
          ownLines: tops.slice(1).every((t, k) => t.top >= tops[k].bottom - 1) };
        box.remove(); return r; }""")
    check("the checker's issues show one paragraph each under the summary, each starting with its bold check name",
          audit["head"] == "The checker agrees with the answer but noted 2 issues." and audit["ownLines"] and all(audit["bold"])
          and audit["items"] == ["Answer reasoning: The lower bound is not argued.", "Feedback error: Feedback A is wrong; it says n."], json.dumps(audit))
    expls = H.evaluate("""() => { const e = document.querySelectorAll('[data-draft]')[0].querySelector('.expls');
        return e && { head: e.querySelector('b').innerText, lines: [...e.querySelectorAll(':scope > div')].map((x) => x.innerText) }; }""")
    check("under Explanations the wrong options come first in letter order, each with its mistake, then the correct one",
          expls == {"head": "Explanations:", "lines": [
              "Option B: Assumes the root never moves;", "Option C: Stops after the first MAX-HEAPIFY call;",
              "Option D: Confuses a max-heap with a min-heap of the last half;",
              "Option A: BUILD-MAX-HEAP sifts down from the last internal node, and the maximum, 16, ends at the root. Thus, this is the correct option."]},
          json.dumps(expls))
    check("the closing sentence is shown on the card only, not saved in the draft's explanation",
          "Thus, this is the correct option" not in get(f"data/users/H/profile/sets/set2/drafts/{H.evaluate('() => S.edit.drafts[0]._id')}")["question"]["explanation"])
    check("hosting is off while drafts are pending", H.is_disabled('[data-act="launch"][data-id="set2"]'))
    meta = get("data/users/H/profile/sets/set2")
    check("drafts are stored under the set and counted in its metadata; the dialog closed",
          len(set2_docs("drafts")) == 2 and meta.get("drafts") == 2 and H.query_selector("#d_scope") is None and H.evaluate("() => S.draftQuotaLeft") == 48, str(meta))
    ids = H.eval_on_selector_all("[data-draft]", "els => els.map((e) => e.dataset.draft)")
    H.click(f'[data-act="draftAccept"][data-id="{ids[1]}"]'); H.wait_for_function("() => S.edit && S.edit.qs.length === 1", timeout=6000); sleep(0.4)
    q = set2_docs("q")[0][1]
    check("an accepted draft is stored with origin ai_draft and its drafting record",
          q.get("origin") == "ai_draft" and q["ai"]["model"] == "claude-sonnet-5-5" and q["ai"]["verifierModel"] == "gpt-6.1-terra"
          and q["ai"]["promptVersions"]["draft"] == "qgen-draft-v2" and q["ai"]["verify"]["status"] == "agree" and q["ai"]["editedBeforeAccept"] is False
          and q["ai"]["distractorRationales"]["B"].startswith("Multiplies") and q["ai"]["acceptedBy"] == "H" and "distractor_rationales" not in q, json.dumps(q)[:300])
    check("its provenance says who drafted, checked and accepted it",
          "Drafted by claude-sonnet-5-5 on" in q.get("provenance", "") and "verified by gpt-6.1-terra: agree; reviewed and accepted by the host on" in q.get("provenance", ""), q.get("provenance", ""))
    H.click(f'[data-act="draftEdit"][data-id="{ids[0]}"]'); H.wait_for_selector("#q_expl", timeout=4000)
    check("editing a draft opens the question editor as 'Edit AI draft'", "Edit AI draft" in H.inner_text(".dialog h2") and H.inner_text('[data-act="saveQ"]') == "Save and accept")
    H.fill("#q_expl", H.input_value("#q_expl") + " Checked by the host.")
    H.click('[data-act="saveQ"]'); H.wait_for_function("() => S.edit && S.edit.qs.length === 2 && !S.edit.drafts.length", timeout=6000); sleep(0.4)
    q2 = [v for k, v in set2_docs("q") if v["ai"]["verify"]["status"] == "disagree"][0]
    check("an edited draft is marked editedBeforeAccept and says so in provenance",
          q2["ai"]["editedBeforeAccept"] is True and "reviewed, edited and accepted" in q2["provenance"] and q2["explanation"].endswith("Checked by the host."))
    meta = get("data/users/H/profile/sets/set2")
    check("with no drafts left, the set can be hosted again", not H.is_disabled('[data-act="launch"][data-id="set2"]') and meta.get("drafts") == 0 and meta.get("count") == 2 and not set2_docs("drafts"), str(meta))
    H.click('[data-act="draftOpen"]'); H.wait_for_selector("#d_go", timeout=4000)
    check("the form shows the quota left after a draft", "48 of 50 questions left today" in H.inner_text(".dialog"))
    check("both quota numbers are bold", H.eval_on_selector_all(".dialog p.muted b", "els => els.map((e) => e.innerText)") == ["48", "50"])
    H.click("#d_go"); H.wait_for_selector('[data-act="draftDiscard"]', timeout=8000)
    for _ in range(2):
        H.click('[data-act="draftDiscard"]'); H.wait_for_selector('[data-act="mOk"]', timeout=4000); H.click('[data-act="mOk"]'); sleep(0.5)
    check("discarded drafts are deleted and never reach the set", not set2_docs("drafts") and len(set2_docs("q")) == 2 and get("data/users/H/profile/sets/set2").get("drafts") == 0)
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="launch"][data-id="set1"]', timeout=6000)

    # Built-in bank editing: admins add, edit and delete one question at a time; players see no controls.
    bank_ids = lambda: sorted(k for k in page.evaluate("() => [...__FB.docs.keys()]") if k.startswith("bank/"))
    H.click('[data-act="tab"][data-tab="bank"]'); H.wait_for_selector('[data-act="bankEditQ"][data-id="bk1"]', timeout=6000)
    H.click('[data-act="bankNewQ"]'); H.wait_for_selector("#q_prompt", timeout=4000)
    check("New question in the bank opens the editor in bank mode", "New bank question" in H.inner_text(".dialog h2"))
    H.fill("#q_prompt", "Which structure gives O(1) find-min?")
    for k, o in enumerate(["Unsorted array", "Binary min-heap", "Stack", "Queue"]):
        H.fill(f"#q_o{k}", o)
    H.check('input[name="q_c"][value="1"]'); H.click('[data-act="saveQ"]'); sleep(0.6)
    added = [k for k in bank_ids() if k not in ("bank/bk1", "bank/bk2")]
    nq = get(added[0]) if len(added) == 1 else {}
    check("a new bank question is saved to bank/{id} with its provenance, and the count updates",
          nq.get("prompt", "").startswith("Which structure") and nq.get("correct") == 1 and "Written in AlgoArena on" in nq.get("provenance", "")
          and get("meta/bank")["count"] == 3, str(added))
    before = get("bank/bk1")
    H.click('[data-act="bankEditQ"][data-id="bk1"]'); H.wait_for_selector("#q_o1", timeout=4000)
    check("Edit opens the bank question in the editor", "Edit bank question" in H.inner_text(".dialog h2") and H.input_value("#q_prompt") == before["prompt"])
    H.fill("#q_o1", "Edited option B"); H.click('[data-act="saveQ"]'); sleep(0.6)
    after = get("bank/bk1")
    check("an edited option is saved in place; fields the form does not show are kept",
          after["options"][1] == "Edited option B" and after.get("chapter") == before.get("chapter") and "Edited in AlgoArena on" in after.get("provenance", ""))
    H.click('[data-act="bankDelQ"][data-id="bk2"]'); H.wait_for_selector('[data-act="mOk"]', timeout=4000); H.click('[data-act="mOk"]'); sleep(0.6)
    check("Delete asks first, then removes the question and updates the count",
          get("bank/bk2") is None and get("meta/bank")["count"] == 2 and H.locator('[data-act="bankDelQ"][data-id="bk2"]').count() == 0)
    with page.expect_download() as dl:
        H.click('[data-act="bankDl"]')
    dumped = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
    check("Download bank as JSON holds the current bank", len(dumped) == 2 and any(q["options"][1] == "Edited option B" for q in dumped), str(len(dumped)))
    A.click('[data-act="tab"][data-tab="bank"]'); A.wait_for_selector(".qcard", timeout=6000)
    check("players see the bank without edit, delete or new-question controls",
          A.locator('[data-act="bankEditQ"], [data-act="bankDelQ"], [data-act="bankNewQ"]').count() == 0)
    H.click('[data-act="tab"][data-tab="sets"]'); H.click('[data-act="editSet"][data-id="set1"]'); H.wait_for_selector('[data-act="editQ"][data-i="1"]', timeout=6000)
    H.click('[data-act="editQ"][data-i="1"]'); H.wait_for_selector("#q_prompt", timeout=4000); H.click('[data-act="saveQ"]'); sleep(0.6)
    check("after bank editing, the set editor still saves into the set", bank_ids() == sorted(["bank/bk1"] + added) and get("data/users/H/profile/sets/set1/q/q2") is not None)
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="launch"][data-id="set1"]', timeout=6000)

    # room
    H.click('[data-act="launch"][data-id="set1"]'); H.wait_for_selector("#l_r")
    check("the reading time defaults to 5 s", H.input_value("#l_r") == "5", H.input_value("#l_r"))
    check("the answer time defaults to 10 s", H.input_value("#l_t") == "10", H.input_value("#l_t"))
    launch = H.inner_text("main")
    check("the launch screen shows the scoring formula, one case per line, and no consent notice",
          "score =" in launch and "if wrong or no answer" in launch and "Players are told before joining" not in launch and "Streaks" not in launch
          and H.evaluate("() => [...document.querySelectorAll('.notice span')].filter((s) => /^(500 \\+|0$)/.test(s.textContent)).every((s) => s.getClientRects().length === 1)"))
    sym = H.evaluate("""() => { const b = document.querySelector('.score-brace').getBoundingClientRect();
        const rows = [...document.querySelectorAll('.score-cases > span:nth-child(odd)')].map((s) => { const r = s.getBoundingClientRect(); return r.top + r.height / 2; });
        const tip = b.top + b.height / 2; return { tipToMid: Math.abs(tip - (rows[0] + rows[1]) / 2), topGap: rows[0] - b.top, bottomGap: b.bottom - rows[1] }; }""")
    check("the brace tip sits midway between the two cases, with equal space above and below",
          sym["tipToMid"] <= 1 and abs(sym["topGap"] - sym["bottomGap"]) <= 1, str(sym))
    gap = H.evaluate("""() => { const p = document.querySelector('.score-params'); const f = document.querySelector('.score-cases').getBoundingClientRect();
        return { gap: p.getBoundingClientRect().top - f.bottom, line: parseFloat(getComputedStyle(p).lineHeight) }; }""")
    check("two blank lines of the explanation's own line height separate it from the formula",
          abs(gap["gap"] - 2 * gap["line"]) <= 2, str(gap))
    if os.environ.get("E2E_SHOTS"):
        H.locator(".notice").first.screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "launch-scoring.png"))
    H.fill("#l_t", "15"); H.fill("#l_r", "3")
    H.click('[data-act="createRoom"]'); H.wait_for_selector(".join-line b", timeout=8000)
    code = H.inner_text(".join-line b").strip()
    lob = H.evaluate("""() => { const q = document.querySelector('#qr').getBoundingClientRect(); const box = document.querySelector('.stage-inner');
        const left = box.getBoundingClientRect().left + parseFloat(getComputedStyle(box).paddingLeft);
        const big = document.querySelector('.lob-code'); const note = document.querySelector('.join-line');
        return { off: Math.abs(q.left - left), under: !!big && q.top >= big.getBoundingClientRect().bottom,
                 below: !!note && note.getBoundingClientRect().top >= q.bottom, text: document.querySelector('.joinboard').innerText }; }""")
    check("the host lobby puts the QR code in the left column under the room code, with one line below it: scan, sign in and enter the room code",
          lob["off"] <= 2 and lob["under"] and lob["below"] and lob["text"].strip().startswith(f"Scan the code, sign in and enter {code}") and "Join at" not in lob["text"]
          and "Players see that" not in lob["text"], str({k: lob[k] for k in ("off", "under", "below")}))
    if os.environ.get("E2E_SHOTS"):
        H.locator(".stage-inner").screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "host-lobby.png"))
    for F in (A, B):
        F.fill("#code", code); F.click('[data-act="join"]'); F.check("#consent"); F.click('.consent-sheet [data-act="join"]'); F.wait_for_selector("text=You're in", timeout=8000)
    H.wait_for_selector("text=2 ready", timeout=8000)
    check("host sees both players (pub query filtered by host)", True)
    H.click('[data-act="hStart"]')

    # Q1
    r = wait_status("question"); sid = r["sid"]
    check("room has a server timestamp for the question", isinstance(r.get("shownSrv"), dict) and "__ts" in r["shownSrv"] and r["readS"] == 3)
    A.wait_for_selector(".answers.locked", timeout=3000); B.wait_for_selector(".answers.locked", timeout=3000)
    check("both players locked during reading", A.locator('[data-act="answer"]').count() == 0 and B.locator('[data-act="answer"]').count() == 0)
    A.wait_for_function("() => { const i = document.querySelector('.qprompt img'); return i && i.complete && i.naturalWidth > 0; }", timeout=4000)
    check("a player sees the uploaded prompt image, loaded from its Storage link",
          A.get_attribute(".qprompt img", "src") == src, A.get_attribute(".qprompt img", "src"))
    check("database refuses an answer written during reading", direct_answer(A, 0) == "permission_denied")
    A.wait_for_selector('[data-act="answer"]', timeout=4500); B.wait_for_selector('[data-act="answer"]', timeout=4500)
    opened = page.evaluate("() => Date.now()")
    check("players unlock at the server's open time (within 0.6 s)", abs(opened - (ms(r["shownSrv"]) + 3000)) < 600, str(opened - ms(r["shownSrv"]) - 3000))
    check("database refuses a client-chosen timestamp", direct_answer(A, 0, srv_server=False) == "permission_denied")
    sleep(1.0); A.click(f'[data-act="answer"][data-i="{(C[0] + 1) % 4}"]')
    A.wait_for_selector("text=Tap another option to change it", timeout=3000)
    check("after answering, a player can still tap the other options", A.locator('[data-act="answer"]').count() == 4 and A.locator(".ans.mine").count() == 1)
    sleep(0.6); A.click(f'[data-act="answer"][data-i="{C[0]}"]')
    sleep(0.4); B.click(f'[data-act="answer"][data-i="{(C[0] + 1) % 4}"]')
    wait_answers(sid, 2, 0)
    for _ in range(80):
        if get(f"rooms/H/answers/A_{sid}_0_c1"):
            break
        sleep(0.05)
    check("a change is stored as a new document, the first one kept", get(f"rooms/H/answers/A_{sid}_0") is not None and (get(f"rooms/H/answers/A_{sid}_0_c1") or {}).get("n") == 1)
    t1 = int(A.inner_text("#ringnum")); sleep(1.6); t2 = int(A.inner_text("#ringnum"))
    check("after answering, the player's countdown keeps running", t2 < t1 < 15, f"{t1} -> {t2}")
    check("everyone has answered, yet the round stays open until time runs out", get("rooms/H")["status"] == "question")
    rc = wait_status("closed", 20)
    check("the round closes when time is up", rc["closed"]["reason"] == "time_up", str(rc["closed"]))
    A.wait_for_selector("text=Your answer is in", timeout=4000)
    check("once time is up the player's answer is final", A.locator('[data-act="answer"]').count() == 0)
    H.click('[data-act="hReveal"]'); wait_status("reveal")
    dash = H.evaluate("() => { const d = document.createElement('div'); d.innerHTML = hostDash(); return d.innerText; }")
    check("the live dashboard says final-answer accuracy with its denominator, not first-attempt",
          re.search(r"Final-answer accuracy, this question: \d+ of \d+ players", dash) and re.search(r"Final-answer accuracy, all revealed: \d+ of \d+ answers", dash) and "First-attempt" not in dash, dash[:400])
    log = get(f"data/users/H/profile/sessions/{sid}/log/q0000")
    rowsA = [x for x in log["submissions"] if x["uid"] == "A"]
    s = {x["uid"]: x for x in log["submissions"] if x["is_final_answer"]}
    check("each selection is a submission row; only the final one counts",
          [x["selection_index"] for x in rowsA] == [1, 2] and [x["is_final_answer"] for x in rowsA] == [False, True]
          and not rowsA[0]["correct"] and rowsA[0]["score"] == 0 and rowsA[1]["correct"], str([(x["selected_option"], x["correct"], x["score"]) for x in rowsA]))
    eA = next(x for x in log["exposures"] if x["uid"] == "A")
    check("the exposure records the first attempt, the number of selections and the final result",
          eA["first_attempt_correct"] is False and eA["n_submissions"] == 2 and eA["final_correct"] is True and eA["time_to_correct_ms"] == s["A"]["elapsed_ms"], str(eA))
    check("timing source is the server for both players", s["A"]["timing_source"] == "server" and s["B"]["timing_source"] == "server")
    check("A's final answer elapsed ~1.6 s from open on the server clock", 1200 <= s["A"]["elapsed_ms"] <= 2600, str(s["A"]["elapsed_ms"]))
    check("B elapsed ~2 s despite a -5 s device clock", 1500 <= s["B"]["elapsed_ms"] <= 3000, str(s["B"]["elapsed_ms"]))
    check("client-measured elapsed recorded alongside", all(isinstance(x["client_elapsed_ms"], int) and abs(x["client_elapsed_ms"] - x["elapsed_ms"]) < 700 for x in log["submissions"]), str([(x["client_elapsed_ms"], x["elapsed_ms"]) for x in log["submissions"]]))
    # The app uses JS Math.round (half up); Python's round() is half-to-even and disagreed whenever elapsed % 30 == 15.
    check("A's score follows the final answer's server elapsed time", s["A"]["correct"] and s["A"]["score"] == math.floor(500 + 500 * (1 - s["A"]["elapsed_ms"] / 15000) + 0.5), f'{s["A"]["score"]} at {s["A"]["elapsed_ms"]} ms')
    # The 250 ms grace window after T: a correct answer in it counts (t is clamped to T, so 500 points), a later one
    # times out, and the export notes say so.
    g = H.evaluate("() => ({ t: [timing({ srv: 15100 }, 1, 0, 15000, 1), timing({ srv: 15300 }, 1, 0, 15000, 1)].map((x) => [x.ok, x.to, x.el]), note: TIMESTAMP_SEMANTICS.scoring })")
    check("a correct answer 100 ms after T counts, one 300 ms after T times out, and the export notes match",
          g["t"] == [[True, False, 15100], [False, True, 15300]] and "after T has t clamped to T and scores 500" in g["note"], str(g))
    check("log uses the server open time", log["answers_open_at_ms"] - log["shown_at_ms"] == 3000 and log["shown_at_ms"] == ms(r["shownSrv"]))
    A.wait_for_selector(".feedback-big", timeout=4000)
    check("A sees Correct", "Correct" in A.inner_text(".feedback-big"))

    # Q2: open early; the host stops answers by hand
    H.dblclick('[data-act="hNext"]'); r2 = wait_status("question"); sleep(0.6)
    check("a double click on Next moves on by one question only", get("rooms/H")["qIndex"] == 1, str(get("rooms/H")["qIndex"]))
    B.wait_for_selector(".answers.locked", timeout=3000); sleep(0.2)
    H.click('[data-act="hOpenNow"]'); B.wait_for_selector('[data-act="answer"]', timeout=3000)
    r2 = get("rooms/H")
    check("open-now stores a server timestamp earlier than shown + 3 s", r2.get("openNowSrv") and ms(r2["openNowSrv"]) - ms(r2["shownSrv"]) < 2500)
    sleep(1.0); B.click(f'[data-act="answer"][data-i="{C[1]}"]'); wait_answers(sid, 1, 1)
    check("database refuses rewriting a selection", direct_answer(B, 1) == "permission_denied")
    A.wait_for_selector('[data-act="answer"]', timeout=3000); A.click(f'[data-act="answer"][data-i="{(C[1] + 1) % 4}"]')
    wait_answers(sid, 2, 1); H.click('[data-act="hClose"]'); wait_status("closed"); H.click('[data-act="hReveal"]'); wait_status("reveal")
    log2 = get(f"data/users/H/profile/sessions/{sid}/log/q0001"); s2 = {x["uid"]: x for x in log2["submissions"]}
    check("B scored from the early open (~1 s)", s2["B"]["correct"] and 600 <= s2["B"]["elapsed_ms"] <= 2200, str(s2["B"]["elapsed_ms"]))
    check("database refuses answers while the room is not taking them", direct_answer(A, 1) == "permission_denied")

    # Q3 and end
    H.click('[data-act="hNext"]'); wait_status("question")
    A.wait_for_selector('[data-act="answer"]', timeout=6000); B.wait_for_selector('[data-act="answer"]', timeout=6000)
    A.click(f'[data-act="answer"][data-i="{C[2]}"]'); B.click(f'[data-act="answer"][data-i="{C[2]}"]')
    wait_answers(sid, 2, 2); H.click('[data-act="hClose"]'); wait_status("closed"); H.click('[data-act="hReveal"]'); wait_status("reveal")
    A.wait_for_selector('.refs [data-act="openRef"]', timeout=4000); A.click('.refs [data-act="openRef"]')
    page.evaluate("() => { __FB.aiFailNext = 1; }")  # the first AI call gets HTTP 529
    sleep(1.5); H.click('[data-act="hNext"]'); wait_status("ended", 15)
    A.wait_for_selector(".review details", timeout=6000)
    check("A's review lists 3 questions", A.locator(".review details").count() == 3)
    check("other players' answers are unreadable to A", A.evaluate("(sid) => DB.doc(`rooms/H/answers/B_${sid}_0`).get().then(() => 'read', (e) => e.code)", sid) == "permission_denied")
    # Room privacy (M-02): the shared room has no board; each player reads only their own score and rank.
    rd = lambda F, path: F.evaluate("(p) => DB.doc(p).get().then((s) => s.exists ? 'read' : 'missing', (e) => e.code)", path)
    check("the shared room carries no per-player board", "board" not in get("rooms/H") and get("rooms/H/priv/board")["sid"] == sid)
    check("the full board is unreadable to a player", rd(A, "rooms/H/priv/board") == "permission_denied")
    check("a player reads their own score but not another player's", rd(A, "rooms/H/me/A") == "read" and rd(A, "rooms/H/me/B") == "permission_denied")
    check("a player's score document holds rank and count, not other uids", set(get("rooms/H/me/A")) == {"sid", "asOf", "b", "rank", "n"} and get("rooms/H/me/A")["n"] == 2)
    check("rooms cannot be listed by code", A.evaluate("() => DB.collection('rooms').where('code', '==', 'X').get().then(() => 'read', (e) => e.code)") == "permission_denied")
    check("the room code is released when the game ends", get(f"codes/{r2['code']}") is None)

    # AI learning reports through the coach function
    aidoc = lambda u: get(f"data/users/H/profile/sessions/{sid}/ai/{u}") or {}
    for _ in range(600):
        if all(aidoc(u).get("status") == "ready" for u in ("A", "B", "_class")):
            break
        sleep(0.05)
    check("personal reports ready for both players and the class report ready", all(aidoc(u).get("status") == "ready" for u in ("A", "B", "_class")), str({u: aidoc(u).get("status") for u in ("A", "B", "_class")}))
    cmd = aidoc("_class").get("md") or ""
    check("the class report states final-answer accuracy with its denominator and never says first-attempt",
          re.search(r"overall final-answer accuracy \d+% \(\d+ correct of \d+ questions shown\)", cmd) is not None and "first-attempt" not in cmd.lower(),
          next((l for l in cmd.splitlines() if "accuracy" in l), ""))
    check("report provenance records the model", aidoc("A").get("model") == "claude-sonnet-5-5", str(aidoc("A").get("model")))
    foot = H.evaluate("() => reportDialog('x', { model: 'claude-sonnet-5-5', words: 235, promptVersion: 'coach-class-v1', metricsHash: '0b73546dde410c37', generatedAt: 1, generatedBy: 'host' })")
    check("the report footer reads 'Generated by <model>, <n> words.' only",
          "Generated by claude-sonnet-5-5, 235 words." in foot and "evidence snapshot" not in foot and "coach-class-v1" not in foot)
    check("report headings read 'AI interpretation' without the parenthetical",
          all("## AI interpretation\n" in (aidoc(u).get("md") or "") and "not a measurement of ability" not in (aidoc(u).get("md") or "") for u in ("A", "_class")))
    A.wait_for_selector('[data-act="myDl"]', timeout=8000)
    check("A receives the report on the end screen", "Download .md" in A.inner_text('[data-act="myDl"]'))
    caution = "AI advice can be wrong. You may ask course staff about feedback."
    check("the end-screen report carries the study's AI caution", caution in A.inner_text("body"))
    if os.environ.get("E2E_SHOTS"):
        A.locator('[data-act="myDl"]').locator("xpath=../..").screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "report-caution.png"))
    lc = A.evaluate("() => { const a = [...document.querySelectorAll('.stage a')].find((x) => !x.classList.contains('btn')); return a ? getComputedStyle(a).color : null; }")
    check("resource links on the stage use the high-contrast color", lc == "rgb(17, 17, 17)", str(lc))
    dlg = H.evaluate("() => [reportDialog('x', null), reportDialog('x', { model: 'm', words: 1 })]")
    check("a student's own saved report shows the AI caution; the host's report view does not", caution in dlg[0] and caution not in dlg[1])
    link = H.evaluate("() => { const d = document.createElement('div'); d.innerHTML = consentSheet(); const a = [...d.querySelectorAll('a')].find((x) => x.textContent === 'Click to learn more.'); return a ? [a.getAttribute('href'), a.target, a.rel, a.parentElement.textContent, a.getAttribute('aria-label')] : null; }")
    check("the consent line ends with 'Click to learn more.', linking the study information in a new tab",
          link and link[0] == "https://docs.google.com/document/d/1QRinrzUdTy6GWB_7RnLM2zMooF_lh6soGCuvGA50sQk/edit?usp=sharing" and link[1] == "_blank" and "noopener" in link[2]
          and link[3].endswith("for this session. Click to learn more.") and link[4].startswith("Click to learn more") and "(opens in a new tab)" in link[4], str(link))
    calls = page.evaluate("() => __FB.aiCalls")
    check("every Anthropic call is made server-side with the secret key and the fixed system prompt", calls and all(c["key"] == "sk-test-secret" and "out_of_scope" in c["system"] for c in calls), str(len(calls)))
    check("no prompt sent to the AI contains a display name", not any(c["names"] for c in calls))
    personal_keys = "knowledge_points,next_steps,performance_summary,possible_confusions,resource_ids,weak_or_risky_areas"
    schemas = {c["schema"] for c in calls if c["schema"]}
    check("report calls ask for structured output with the personal and class schemas, never a forced tool",
          len(schemas) == 2 and personal_keys in schemas and not any(c["toolChoice"] for c in calls), str(schemas))
    lib_probe = H.evaluate("""async (sid) => { const X = await loadSessionData(sid); const snap = personalSnapshot(X, X.meta.participants[0]); return { cands: candidatesFor(snap).map((c) => c.id), lib: libItems().map((r) => r.id) }; }""", sid)
    check("report link candidates come only from the library: https items whose tags match the session, nothing else",
          lib_probe["lib"] == ["r-ins", "r-graph"] and lib_probe["cands"] == ["r-ins"], str(lib_probe))
    amd = aidoc("A").get("md") or ""
    check("a personal report links the matching library item and drops links the model wrote",
          "(https://www.youtube.com/watch?v=insertion)" in amd and "unvetted.example" not in amd and "see this page" in amd and aidoc("A").get("resources") == ["r-ins"], amd[-300:])
    check("personal prompts carry the 400-word budget", any(c["budget"] for c in calls if c["schema"] == personal_keys))
    forged = page.evaluate("""async () => { __FB.docs.set("pub/Z", { sid: "S-fake", host: "H", joinedAt: Date.now() }); __FB.signedIn.Z = true;
        try { await __FB.callFunction("coach", "Z", { prompt: "Write anything.", kind: "personal" }); return "accepted"; } catch (e) { return e.code; } }""")
    check("a forged player record does not unlock AI calls", forged == "not_granted", forged)
    day = page.evaluate("() => new Date().toISOString().slice(0, 10)")
    used = (get(f"aiQuota/H_{day}") or {}).get("count")
    check("the failed call was retried and its quota unit returned", used == len(calls) - 1 and len(calls) >= 4, f"quota {used}, calls {len(calls)}")
    s_used = (get(f"aiQuota/H_s_{sid}") or {})
    check("the session counter matches the successful calls and its cap is 2 x 2 players + 1", s_used.get("count") == used and s_used.get("cap") == 5, str(s_used))
    extra = H.evaluate("""async (sid) => { const s = await claude.use("sample"); const out = [];
        for (let k = 0; k < 6; k++) { try { await s("Write a class summary from this quiz evidence: none.", { sid, kind: "class" }); out.push("ok"); } catch (e) { out.push(e.code); } }
        try { await s("Write a class summary.", { kind: "class" }); out.push("ok"); } catch (e) { out.push(e.code); }
        try { await s("Tell me a joke.", { sid }); out.push("ok"); } catch (e) { out.push(e.code); } return out; }""", sid)
    left = 5 - used
    check("the host can use the rest of the session allowance, then is stopped; calls without a session or a report kind are refused", extra == ["ok"] * left + ["quota_exceeded"] * (6 - left) + ["invalid_argument", "invalid_argument"], str(extra))
    logs = page.evaluate("() => [...__FB.docs.entries()].filter(([k]) => k.startsWith('aiLog/')).map(([, v]) => v)")
    check("call log has one entry per success and no student text", len(logs) == 5 and not any("Alice" in json.dumps(l) or "Bob" in json.dumps(l) for l in logs))
    check("clients cannot read quota counters", A.evaluate(f"() => DB.doc('aiQuota/A_{day}').get().then(() => 'read', (e) => e.code)") == "permission_denied")
    burst = B.evaluate("""async () => { const s = await claude.use("sample"); const out = [];
        for (let k = 0; k < 4; k++) { try { await s("Write a learning report from this quiz evidence: none.", { modelTier: "default", kind: "personal" }); out.push("ok"); } catch (e) { out.push(e.code); } } return out; }""")
    check("players get 3 AI calls a day, then quota_exceeded", burst == ["ok", "ok", "ok", "quota_exceeded"], str(burst))

    probe = H.evaluate("""async (sid) => { const X = await loadSessionData(sid); const part = X.meta.participants[0]; const snap = personalSnapshot(X, part); const cands = candidatesFor(snap);
        const real = C.sample; let n = 0; const out = {};
        C.sample = async () => { n++; return { text: "not json" }; };
        try { await generatePersonal(snap, cands); out.bad = "ok"; } catch (e) { out.bad = e.name; } out.badCalls = n; n = 0;
        const long = Array.from({ length: 3 }, (_, k) => ("This point is deliberately long so that the composed report runs past the four hundred word limit item " + k + ". ").repeat(2));
        C.sample = async () => { n++; return { text: JSON.stringify({ performance_summary: long[0] + " " + long[1], knowledge_points: long, weak_or_risky_areas: long, possible_confusions: long, next_steps: long, resource_ids: [] }) }; };
        const g = await generatePersonal(snap, cands); out.longCalls = n; out.words = g.words; C.sample = real; return out; }""", sid)
    check("an unparseable AI reply is not retried (one call, then the report fails)", probe["bad"] == "SyntaxError" and probe["badCalls"] == 1, str(probe))
    check("a long report is shortened locally to 400 words or fewer without a second call", probe["longCalls"] == 1 and probe["words"] <= 400, str(probe))

    # Question import keeps option feedback in option objects, the goal and the file's label; links must be https.
    imp = H.evaluate("""() => { const f = { id: "G1", goal: "Explain the worst case", prompt: "Worst case of INSERTION-SORT?", correct: 1, explanation: "Reverse order.",
        options: [{ text: "Θ(n)", feedback: "Best case only" }, { text: "Θ(n²)", feedback: "Right" }, { text: "Θ(log n)", feedback: "No" }, { text: "Θ(1)", feedback: "No" }],
        references: [{ title: "Notes", url: "https://example.org/n" }] };
      const q = normQ(f, 0); const old = normQ({ ...f, references: [{ title: "Old", url: "http://example.org/n" }] }, 0);
      const js = refsHtml([{ kind: "url", title: "x", url: "javascript:alert(1)" }], 0);
      return { fb: q.optFeedback, opts: q.options, goal: q.goal, label: q.sourceLabel, ok: [...validateQ(q), ...refErrors(q)], old: [...validateQ(old), ...refErrors(old)], oldPlays: validateQ(old), js }; }""")
    check("import reads feedback written inside option objects and keeps the goal and the file's label",
          imp["fb"] == ["Best case only", "Right", "No", "No"] and imp["opts"] == ["Θ(n)", "Θ(n²)", "Θ(log n)", "Θ(1)"] and imp["goal"] == "Explain the worst case" and imp["label"] == "G1" and imp["ok"] == [], str(imp))
    check("import rejects a non-https link with the reason, but a saved set with one still plays; a javascript: URL is never a link",
          imp["old"] == ["reference 1 must be an https:// link"] and imp["oldPlays"] == [] and "<a" not in imp["js"] and "javascript:alert(1)" in imp["js"], str((imp["old"], imp["js"])))

    # export
    H.click('[data-act="openSession"]'); H.wait_for_selector("text=Research export", timeout=6000); sleep(1.0)
    ex = H.evaluate("() => buildExport([S.sess.sid], false)")
    check("export: reading time, server timing, client elapsed", ex["sessions"][0]["reading_time_s"] == 3 and all(x["timing_source"] == "server" and "client_elapsed_ms" in x for x in ex["submissions"]))
    sdoc = get(f"data/users/H/profile/sessions/{sid}") or {}
    evq = "(sid) => [...__FB.docs.entries()].filter(([k]) => k.startsWith(`data/users/H/profile/sessions/${sid}/events/`)).map(([k, v]) => ({ k, pid: v.pid, sid: v.sid, n: (v.events || []).length, late: v.late || [] }))"
    evdocs = page.evaluate(evq, sid)
    check("each participant's events are kept in their own document under the session, not in the session document",
          sdoc.get("eventsStore") == "per-participant" and "participantEvents" not in sdoc and len(evdocs) == 2
          and all(d["sid"] == sid and d["k"].endswith("/" + d["pid"]) and d["n"] > 0 for d in evdocs), str(evdocs))
    check("the export's event rows come from those documents and each carries the session id",
          len(ex["events"]) >= sum(d["n"] for d in evdocs) and all(e["session_id"] == sid for e in ex["events"]), str(len(ex["events"])))
    pidA = H.evaluate("() => S.sess.meta.participants.find((p) => p.uid === 'A').pid")
    page.evaluate("""(sid) => { const p = __FB.docs.get('pub/A'); __FB.savedPubA = p; __FB.docs.set('pub/A', { ...p, sid, events: [...(p.events || []), { t: 'reference_opened', at: 4102444800000, q: 2, ref: 0, phase: 'post' }] }); }""", sid)
    late = H.evaluate("""async (sid) => { await importLateEvents(S.sess); await importLateEvents(S.sess); const X = await loadSessionData(sid); return X.meta.lateEvents.filter((e) => e.at === 4102444800000).length; }""", sid)
    page.evaluate("() => __FB.docs.set('pub/A', __FB.savedPubA)")
    adoc = next((d for d in page.evaluate(evq, sid) if d["pid"] == pidA), {})
    check("an event that reaches a player's record after the game is added once to that player's document and to the export",
          late == 1 and sum(1 for e in adoc.get("late", []) if e.get("at") == 4102444800000) == 1, str((late, adoc.get("late"))))
    finals = [x for x in ex["submissions"] if x["is_final_answer"]]
    check("export has 7 submission rows (A changed once), 6 of them final, and 6 exposures",
          len(ex["submissions"]) == 7 and len(finals) == 6 and len(ex["exposures"]) == 6,
          str((len(ex["submissions"]), len(finals), len(ex["exposures"]))))
    scols = H.evaluate("() => COLS.sessions")
    srow = (ex.get("sessions") or [{}])[0]
    check("export (M-19, M-49): sessions.csv records the scoring rule version and the rehearsal flag; this game is not a rehearsal",
          "scoring_version" in scols and "is_rehearsal" in scols and srow.get("scoring_version") == "qhoot-score-v1" and srow.get("is_rehearsal") is False,
          str((srow.get("scoring_version"), srow.get("is_rehearsal"))))
    cols = H.evaluate("() => COLS.questions")
    oi = cols.index("origin")
    check("export (schema 5): questions.csv says each question's origin; human-written ones read as human",
          cols[oi:oi + 4] == ["origin", "ai_model", "ai_prompt_version", "ai_edited"] and all(x["origin"] == "human" and x["ai_model"] == "" and x["ai_edited"] == "" for x in ex["questions"]),
          str([(x["origin"], x["ai_model"], x["ai_edited"]) for x in ex["questions"]]))
    check("export (schema 6): questions.csv carries the full question: label, goal, explanation, option feedback and reference URLs",
          cols[-8:] == ["source_label", "goal", "explanation", "feedback_a", "feedback_b", "feedback_c", "feedback_d", "references"]
          and all(x["explanation"] == q["explanation"] and [x["feedback_" + c] for c in "abcd"] == [str(f or "") for f in (q.get("optFeedback") or [""] * 4)] for x, q in zip(ex["questions"], Q))
          and ex["questions"][2]["references"] == [{"kind": "url", "title": "CLRS 4e, Section 2.1", "url": "https://example.org/clrs-2-1", "text": ""}],
          str(ex["questions"][2]["references"]))
    cells = H.evaluate("() => csv([{ a: '=HYPERLINK(1)', b: '-1', c: '+3 more', d: 'Θ(n²)', e: -2, f: '@x' }], ['a', 'b', 'c', 'd', 'e', 'f']).split('\\r\\n')[1]")
    check("CSV cells a spreadsheet would run as a formula get an apostrophe; numbers and math text are unchanged", cells == "'=HYPERLINK(1),-1,'+3 more,Θ(n²),-2,'@x", cells)
    with page.expect_download() as dl:
        H.click('[data-act="aiBatch"]')
    with zipfile.ZipFile(dl.value.path()) as z:
        names = z.namelist(); pcsv = z.read("provenance.csv").decode("utf-8") if "provenance.csv" in names else ""
        pjson = json.loads(z.read("provenance.json")) if "provenance.json" in names else {"reports": []}
    rows = pjson["reports"]
    check("the reports zip carries provenance: model, prompt version and evidence snapshot per report, keyed by research id",
          pcsv.startswith("kind,pid,version,parent_version,model,model_tier,prompt_version,evidence_snapshot,generated_at,generated_by,words,resources")
          and sorted(r["kind"] for r in rows) == ["class", "personal", "personal"]
          and all(r["model"] == "claude-sonnet-5-5" and r["prompt_version"] and r["evidence_snapshot"] and r["evidence"] for r in rows)
          and all(r["pid"].startswith("P-") for r in rows if r["kind"] == "personal") and "Alice" not in pcsv,
          str((names, [(r["kind"], r["pid"]) for r in rows])))
    with zipfile.ZipFile(dl.value.path()) as z:
        alltext = "".join(z.read(n).decode("utf-8") for n in z.namelist())
    check("the reports zip contains no display name in any file or file name",
          not any(x in alltext or x in " ".join(names) for x in ("Alice", "Bob")) and all(re.fullmatch(r"reports/P-[0-9a-f]{12}\.md", n) for n in names if n.startswith("reports/")), str(names))

    # Regenerating a ready report keeps the first version (M-25). A failed regeneration leaves the ready text in place.
    first_class = aidoc("_class")
    page.evaluate("() => { for (const k of [...__FB.docs.keys()]) if (k.startsWith('aiQuota/')) __FB.docs.delete(k); __FB.aiFailNext = 5; }")
    H.click('[data-act="aiClass"]')
    for _ in range(200):
        if (aidoc("_class").get("regen") or {}).get("status") == "failed": break
        sleep(0.1)
    check("a failed regeneration keeps the ready class report and records the failure",
          aidoc("_class").get("status") == "ready" and aidoc("_class").get("md") == first_class["md"] and (aidoc("_class").get("regen") or {}).get("status") == "failed",
          str((aidoc("_class").get("version"), aidoc("_class").get("regen"))))
    page.evaluate("() => { for (const k of [...__FB.docs.keys()]) if (k.startsWith('aiQuota/')) __FB.docs.delete(k); __FB.aiFailNext = 0; }")
    H.click('[data-act="aiClass"]')
    for _ in range(200):
        if aidoc("_class").get("version") == 2: break
        sleep(0.1)
    v1, v2 = get(f"data/users/H/profile/sessions/{sid}/ai/_class/versions/v1"), get(f"data/users/H/profile/sessions/{sid}/ai/_class/versions/v2")
    check("regenerating the class report adds version 2 and keeps version 1 unchanged",
          aidoc("_class").get("version") == 2 and aidoc("_class").get("parentVersion") == 1 and v1 and v2 and v1["md"] == first_class["md"] and v1["generatedAt"] == first_class["generatedAt"],
          str((aidoc("_class").get("version"), bool(v1), bool(v2))))
    with page.expect_download() as dl:
        H.click('[data-act="aiBatch"]')
    with zipfile.ZipFile(dl.value.path()) as z:
        names2 = z.namelist(); rows2 = json.loads(z.read("provenance.json"))["reports"]
    check("the reports zip then carries both class report versions with their parent",
          "class-report-v1.md" in names2 and "class-report-v2.md" in names2 and [(r["version"], r["parent_version"]) for r in rows2 if r["kind"] == "class"] == [(1, None), (2, 1)], str(names2))

    # Northeastern email sign-in, with the mock recording links instead of mailing them.
    page.evaluate("() => __FB.addFrame('pE', 'E', 0)")
    E = frame_for("E"); E.wait_for_selector("#neu", timeout=8000)
    E.fill("#neu", "liu.yika@gmail.com"); E.click('[data-act="gateSend"]'); E.wait_for_selector('[role="alert"]', timeout=4000)
    check("an address outside Northeastern is refused before any email is sent",
          "Use your Northeastern email." in E.inner_text('[role="alert"]') and not page.evaluate("() => (__FB.emailLinks || []).length"))
    E.fill("#neu", ""); E.type("#neu", "student.e")
    dom = E.evaluate("""() => { const i = document.querySelector('#neu'), d = document.querySelector('.emailbox .dom');
        return { shown: !d.hidden, gap: Math.round(d.getBoundingClientRect().left - i.getBoundingClientRect().right) }; }""")
    check("while a name is typed, a grey @northeastern.edu follows it directly", dom["shown"] and abs(dom["gap"]) <= 3, str(dom))
    E.click('[data-act="gateSend"]'); E.wait_for_selector("text=Check your email", timeout=6000)
    links = page.evaluate("() => __FB.emailLinks")
    check("the link goes to name@northeastern.edu, is handled in the app, and returns to this page",
          len(links) == 1 and links[0]["email"] == "student.e@northeastern.edu" and links[0]["inApp"] and "u=E&" in links[0]["url"], json.dumps(links)[:240])
    E.goto(links[0]["url"]); E.wait_for_selector("#dn", timeout=10000)
    check("opening the link signs the student in (a new player picks a display name) and clears it from the address",
          "oobCode" not in E.url and E.evaluate("() => S.uid") == "E", E.url)

    page.evaluate("() => __FB.addFrame('pE2', 'E2', 0)")
    E2 = frame_for("E2"); E2.wait_for_selector("#neu", timeout=8000)
    E2.type("#neu", "student.f"); E2.click('[data-act="gateSend"]'); E2.wait_for_selector("text=Check your email", timeout=6000)
    link2 = page.evaluate("() => __FB.emailLinks[1].url")
    E2.evaluate("() => localStorage.removeItem('aaSignInEmail')")
    E2.goto(link2); E2.wait_for_selector("text=Confirm your email", timeout=10000)
    check("a link opened in another browser asks for the address again", E2.query_selector("#neu") is not None)
    E2.type("#neu", "other.x"); E2.click('[data-act="gateFinish"]'); E2.wait_for_selector('[role="alert"]', timeout=4000)
    check("a different address does not finish the sign-in", "isn't the email this link was sent to" in E2.inner_text('[role="alert"]'))
    E2.fill("#neu", "student.f"); E2.click('[data-act="gateFinish"]'); E2.wait_for_selector("#dn", timeout=10000)
    check("the same address finishes the sign-in", E2.evaluate("() => S.uid") == "E2")

    page.evaluate("() => __FB.addFrame('pE3', 'E3', 0)")
    E3 = frame_for("E3"); E3.wait_for_selector("#neu", timeout=8000)
    E3.goto(link2.replace("u=E2&", "u=E3&")); E3.wait_for_selector("text=Confirm your email", timeout=10000)
    E3.type("#neu", "student.f"); E3.click('[data-act="gateFinish"]'); E3.wait_for_selector('[role="alert"]', timeout=4000)
    check("a used link is refused with a request for a new one", "expired or was already used" in E3.inner_text('[role="alert"]') and E3.evaluate("() => S.gate.step") == "enter")

    # End game early (M-18): the current question is revealed and scored before the game ends, and the early end is logged.
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="launch"][data-id="set1"]', timeout=8000)
    H.click('[data-act="launch"][data-id="set1"]'); H.wait_for_selector("#l_r"); H.fill("#l_t", "15"); H.fill("#l_r", "3")
    check("the rehearsal box is unchecked by default", not H.is_checked("#l_reh"))
    H.check("#l_reh")
    if os.environ.get("E2E_SHOTS"): H.locator(".panel.stack").screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "launch-rehearsal.png"))
    H.click('[data-act="createRoom"]'); H.wait_for_selector(".join-line b", timeout=8000); code3 = H.inner_text(".join-line b").strip()
    A.click('[data-act="home"]'); A.wait_for_selector("#code", timeout=8000); sleep(2.0)  # let the home lists load and re-render first
    A.fill("#code", code3); A.click('[data-act="join"]'); A.check("#consent"); A.click('.consent-sheet [data-act="join"]'); A.wait_for_selector("text=You're in", timeout=8000)
    H.wait_for_selector("text=1 ready", timeout=8000); H.click('[data-act="hStart"]')
    sid3 = wait_status("question")["sid"]
    A.wait_for_selector('[data-act="answer"]', timeout=6000); A.click(f'[data-act="answer"][data-i="{C[0]}"]'); wait_answers(sid3, 1, 0)
    H.click('[data-act="hEnd"]'); H.wait_for_selector("text=revealed and scored first", timeout=4000); H.click('[data-act="mOk"]')
    wait_status("ended", 15); sleep(0.5)
    meta3 = get(f"data/users/H/profile/sessions/{sid3}") or {}
    early = [e for e in meta3.get("hostEvents", []) if e.get("t") == "ended_early"]
    logs3 = page.evaluate("(sid) => [...__FB.docs.keys()].filter((k) => k.startsWith(`data/users/H/profile/sessions/${sid}/log/`)).length", sid3)
    b3 = (get("rooms/H/priv/board") or {})
    check("End game during a question reveals and scores it first, ends the game, and logs the early end",
          b3.get("sid") == sid3 and (b3.get("board") or {}).get("A", {}).get("c") == 1 and logs3 == 1
          and len(early) == 1 and early[0].get("q") == 0 and early[0].get("played") == 1 and early[0].get("of") == 3,
          str((logs3, early, (b3.get("board") or {}).get("A"))))
    check("a session launched with the rehearsal box is marked as a rehearsal and records the scoring version",
          meta3.get("rehearsal") is True and (meta3.get("scoring") or {}).get("version") == "qhoot-score-v1", str((meta3.get("rehearsal"), meta3.get("scoring"))))
    wo = H.evaluate("""async (sid) => { const p = `${P.sContent(sid)}/c0`; const cur = await dget(p); const r = [];
      for (const f of [() => DB.doc(p).set(cur), () => DB.doc(p).set({ qs: [] }), () => DB.doc(p).update({ qs: [] }), () => DB.doc(p).delete()])
        r.push(await f().then(() => "ok", (e) => e.code));
      return [r, (await dget(p)).qs.length]; }""", sid3)
    check("the session's question snapshot is write-once: an identical rewrite passes, a change or delete is refused",
          wo[0][0] == "ok" and all(str(c).replace("_", "-") == "permission-denied" for c in wo[0][1:]) and wo[1] == 3, str(wo))
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="tab"][data-tab="sessions"]', timeout=8000); H.click('[data-act="tab"][data-tab="sessions"]')
    H.wait_for_selector(f'[data-act="openSession"][data-id="{sid3}"]', timeout=8000)
    labels = H.evaluate("() => [...document.querySelectorAll('.list .item')].map((e) => e.innerText)")
    check("the hosted sessions list labels only the rehearsal session", sum(", rehearsal" in t for t in labels) == 1 and len(labels) >= 2, str(labels))
    if os.environ.get("E2E_SHOTS"): H.locator(".list").first.screenshot(path=os.path.join(os.environ["E2E_SHOTS"], "sessions-rehearsal.png"))

    # Library file (M-13, M-14): an editor replaces the whole library from JSON; a file with one bad item is refused whole.
    H.click('[data-act="home"]'); H.wait_for_selector('[data-act="tab"][data-tab="lib"]', timeout=8000); H.click('[data-act="tab"][data-tab="lib"]')
    H.wait_for_selector('input[data-up="lib"]', state="attached", timeout=8000)
    al = grid_inputs_aligned(["lt", "lu", "lk"])
    check("in Add a video the Topic keywords input lines up with Title and YouTube URL, its hint below", al["ok"], str(al))
    lib0 = get("meta/lib")
    bad = {"version": "x", "items": [{"id": "ok1", "title": "A", "url": "https://example.org/a", "tags": "graph"},
                                     {"id": "bad2", "title": "B", "url": "http://example.org/b", "tags": "graph"}]}
    H.set_input_files('input[data-up="lib"]', files=[{"name": "bad.json", "mimeType": "application/json", "buffer": json.dumps(bad).encode()}])
    H.wait_for_selector("#toast", timeout=4000); bad_msg = H.inner_text("#toast")
    check("a library file with an http link is refused whole and the library is unchanged",
          "item 2 (bad2) needs an https:// url" in bad_msg and get("meta/lib") == lib0, bad_msg)
    good_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "AI_Resources.json")
    good = json.load(open(good_path))
    H.set_input_files('input[data-up="lib"]', good_path)
    H.wait_for_selector('[data-act="mOk"]', timeout=4000); conf = H.inner_text(".modal-layer")
    H.click('[data-act="mOk"]'); H.wait_for_selector("text=Library loaded", timeout=8000); sleep(0.3)
    lib1 = get("meta/lib") or {}
    it = lib1.get("items") or []
    check("the prepared library file loads: every item, the file's version, a fingerprint and only the app's fields",
          len(it) == len(good["items"]) == 107 and lib1.get("version") == good["version"] and len(lib1.get("hash", "")) == 16
          and lib1.get("source") == "AI_Resources.json" and all(set(x) == {"id", "title", "url", "tags", "kind", "verified"} for x in it)
          and [x["id"] for x in it] == [x["id"] for x in good["items"]] and "with the 107 in AI_Resources.json" in conf,
          str((len(it), lib1.get("version"), lib1.get("hash"), conf[:120])))
    rows = H.evaluate("() => document.querySelectorAll('table tbody tr').length")
    info = H.inner_text("main")
    check("the library tab lists the loaded items with their version and fingerprint",
          rows == 107 and f"Library version {good['version']}, 107 items, fingerprint {lib1.get('hash')}" in info, str((rows, info[:300])))
    if os.environ.get("E2E_SHOTS"):
        H.evaluate("() => { document.querySelectorAll('table tbody tr').forEach((r, i) => { if (i > 4) r.style.display = 'none'; }); document.querySelector('[data-tab=\"lib\"]').closest('.tabs').scrollIntoView(); }")
        for i, sel in enumerate(['.tabs ~ p.muted', '.tabs ~ p.small', '.panel:has(input[data-up="lib"])', '.table-wrap']):
            if H.query_selector(sel): H.locator(sel).first.screenshot(path=os.path.join(os.environ["E2E_SHOTS"], f"library-load-{i}.png"))
    cands = H.evaluate("() => rankResources(libItems(), 'merge sort divide and conquer', 3).map((r) => r.id)")
    check("loaded items feed the report candidates", "clrs02-merge-sort" in cands, str(cands))

    # sign out
    A.click('[data-act="home"]'); A.wait_for_selector('[data-act="signOut"]', timeout=5000); A.click('[data-act="signOut"]')
    A.wait_for_selector("#neu", timeout=8000)
    check("sign out returns to the sign-in screen", True)

    errs = page.evaluate("() => __FB.errs")
    bad = [c for c in cons if "net::ERR" not in c and "Failed to load resource" not in c and "permission" not in c.lower()]
    check("no uncaught errors", not errs, str(errs[:3]))
    check("no unexpected console errors or warnings", not bad, str(bad[:4]))
    page.screenshot(path=f"{ROOT}/shot_b_review.png")
    browser.close()
srv.shutdown()
fails = [r for r in results if not r[1]]
print(f"\n{len(results) - len(fails)}/{len(results)} checks passed"); sys.exit(1 if fails else 0)
