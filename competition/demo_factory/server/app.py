"""Demo Factory v2 API + static frontend.

A session goes: notes -> research (web) -> brief -> questions for gaps -> plan -> build a working app -> change it by chat.
The thinking is in brain.py (openJiuwen SDK + web search). Sessions are kept in memory and saved to sessions.json;
built apps are saved as server/apps/<session>/<version>.html and served at /d/<session>/<version>.
Run: ./run.sh restart   (serves on :8604)
"""
import asyncio
import base64
import hashlib
import html as htmllib
import json
import re
import shutil
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, brain, sizing, studio

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "server" / "sessions.json"
APPS = ROOT / "server" / "apps"
DIST = ROOT / "web" / "dist"
SESSIONS: dict[str, dict] = {}
TASKS: set[asyncio.Task] = set()


def save():
    STORE.write_text(json.dumps(SESSIONS, ensure_ascii=False, indent=1))


def load():
    if STORE.exists():
        SESSIONS.update(json.loads(STORE.read_text()))
        for s in SESSIONS.values():  # a restart mid-task leaves nothing running: let the user retry
            if s["status"] in ("researching", "planning", "building", "changing"):
                step = {"researching": "research", "planning": "plan"}.get(s["status"], "build")
                stop(s, say(s, "The server restarted in the middle of this step.", "服务器在这一步中途重启了，请重试。"), step)
            if (s.get("video") or {}).get("state") == "recording":
                s["video"] = {**s["video"], "state": "failed", "error": "The server restarted while recording"}


@asynccontextmanager
async def lifespan(_):
    load()
    yield


app = FastAPI(title="Demo Factory", lifespan=lifespan)


@app.middleware("http")
async def session_lang(req: Request, call_next):
    m = re.match(r"/api/sessions/(\w+)", req.url.path)
    if m and m[1] in SESSIONS:
        brain.LANG.set(SESSIONS[m[1]].get("lang", "en"))
    return await call_next(req)


def now() -> float:
    return time.time()


def say(s: dict, en: str, zh: str) -> str:
    """A fixed factory line in the session's language."""
    return zh if s.get("lang") == "zh" else en


def msg(s: dict, role: str, kind: str, **kw) -> dict:
    m = {"id": uuid.uuid4().hex[:8], "role": role, "kind": kind, "at": now(), **kw}
    s["thread"].append(m)
    return m


def touch(s: dict):
    s["updated"] = now()
    save()


def stop(s: dict, why: str, retry: str):
    s["status"], s["retry"] = "stopped", retry
    msg(s, "factory", "error", text=why)


def summary(s: dict) -> dict:
    return {k: s[k] for k in ("id", "customer", "title", "status", "seed", "created", "updated")} | {
        "version": len(s["versions"]), "agreed": sum(1 for p in s["points"] if p["value"]), "logo": bool(s.get("logo")), "title_zh": ((s.get("plan") or {}).get("zh") or {}).get("title")}


def get(sid: str) -> dict:
    if sid not in SESSIONS:
        raise HTTPException(404, "No such session")
    return SESSIONS[sid]


def run(sid: str, coro_fn, failed_step: str, what: str):
    """Run a step in the background; any failure stops the session with a retry."""
    async def wrapped():
        try:
            await coro_fn(SESSIONS[sid])
        except Exception as e:  # model, search or network failure: tell the user, keep the session
            s = SESSIONS.get(sid)
            if s:
                stop(s, say(s, f"Something went wrong while {what}", "这一步出错了") + f" ({type(e).__name__}: {str(e)[:120]}).", failed_step)
                touch(s)
    t = asyncio.create_task(wrapped())
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)


def steps(s: dict, m: dict, i: int, state: str):
    m["steps"][i]["state"] = state
    touch(s)


# ---------- research -> questions -> plan ----------

async def research(s: dict):
    m = msg(s, "factory", "steps", steps=[{"label": x, "state": "waiting"} for x in ("Reading your notes", "Searching the web", "Writing the brief")])
    steps(s, m, 0, "running")
    read = await brain.read_notes(s["notes"])
    pts = read.get("points") or {}
    for p in s["points"]:
        p["value"] = pts.get(p["key"]) or None
    s["customer"] = read.get("customer") or "Your customer"
    steps(s, m, 0, "done")

    steps(s, m, 1, "running")
    # one search for who the company is, one for the business area in the notes
    queries = [f"{s['customer']} company overview official website"] + [q for q in (read.get("queries") or []) if q][1:2]
    results = await brain.search(queries) if read.get("customer") else []
    steps(s, m, 1, "done")

    steps(s, m, 2, "running")
    b = await brain.brief(s["notes"], s["customer"], results)
    s["customer"] = b.get("name") or s["customer"]
    src = lambda i: results[i]["url"] if isinstance(i, int) and 0 <= i < len(results) else None
    s["brief"] = {
        "about": b.get("about", ""), "site": b.get("site"), "want": b.get("want", ""),
        "today": b.get("today", ""), "musts": [str(x) for x in b.get("musts", [])][:4],
        "facts": [{"text": str(f.get("text", "")), "url": src(f.get("source")), "title": results[f["source"]]["title"] if src(f.get("source")) else None}
                  for f in b.get("facts") or [] if isinstance(f, dict) and f.get("text")][:4],
        "sources": [{"title": results[i]["title"], "url": results[i]["url"]} for i in b.get("sources", []) if src(i)],
    }
    steps(s, m, 2, "done")
    msg(s, "factory", "brief")
    if not next((p["value"] for p in s["points"] if p["key"] == "job"), None):  # no use case yet: find one first
        return await find_ideas(s)
    await ask(s)


async def find_ideas(s: dict):
    m = msg(s, "factory", "steps", steps=[{"label": x, "state": "waiting"} for x in ("Searching their priorities", "Weighing use cases")])
    steps(s, m, 0, "running")
    c = s["customer"]
    queries = [f"{c} annual report strategy priorities", f"{c} AI assistant chatbot launched in use",  # what they already run
               f"{c} customer complaints", f"{c} backlog manual process staff workload"]  # where real problems show up
    results = await brain.search(queries, 4)
    steps(s, m, 0, "done")
    steps(s, m, 1, "running")
    known = [f["text"] for f in s["brief"].get("facts") or [] if isinstance(f, dict)]
    got = await brain.ideas(s["notes"], c, s["brief"].get("about", ""), results, known)
    cite = lambda i: {"title": results[i]["title"], "url": results[i]["url"]} if isinstance(i, int) and 0 <= i < len(results) else {"title": "Your meeting notes", "url": None}
    s["research"] = {  # the working behind the ideas, shown folded on the Ideas page
        "queries": queries, "sources": [{"title": r["title"], "url": r["url"]} for r in results],
        "findings": [{"text": str(f.get("text", "")), **cite(f.get("source"))} for f in got.get("findings") or [] if isinstance(f, dict) and isinstance(f.get("source"), int)][:5],
        "considered": [{"title": str(x.get("title", "")), "why_not": str(x.get("why_not", ""))} for x in got.get("considered") or [] if isinstance(x, dict)][:6],
    }
    out = []
    for x in (got.get("ideas") or [])[:3]:
        ev = []
        for e in x.get("evidence") or []:
            i = e.get("source")
            if isinstance(i, int) and 0 <= i < len(results):  # proof is public sources only, never the notes
                ev.append({"quote": str(e.get("quote", "")), "title": results[i]["title"], "url": results[i]["url"]})
        if str(x.get("title", "")).isascii() and str(x.get("title", "")).isupper():  # SHOUTED English only; CJK has no case
            x["title"] = str(x["title"]).title()
        out.append({k: str(x.get(k, "")) for k in ("title", "who", "problem", "what")} | {"seen": bool(x.get("seen")) and bool(ev), "evidence": ev})
    steps(s, m, 1, "done")
    if not out:  # nothing usable: fall back to asking
        return await ask(s)
    s["ideas"], s["idea"], s["status"] = out, None, "choosing"
    msg(s, "factory", "text", text=say(s, f"The notes don't name a use case yet, so I looked for where AI would help {c} most. Pick one on the right, or describe your own.",
                                       f"笔记里还没有明确场景，我先查了 {c} 最适合用 AI 的地方。请在右侧选一个，或直接描述你想做的场景。"))
    touch(s)


async def choose_idea(s: dict, title: str, want: str):
    msg(s, "user", "text", text=say(s, f"Let's demo: {title}", f"就演示这个：{title}"))
    set_point(s, "job", title[:80])
    s["brief"]["want"] = want
    s["status"] = "researching"  # busy until the questions exist, so the page keeps polling
    touch(s)
    run(s["id"], ask, "ask", "agreeing the demo")


async def ask(s: dict):
    points = {p["key"]: p["value"] for p in s["points"]}
    got = await brain.questions(s["notes"], {"name": s["customer"], **s["brief"]}, points)
    got = got if isinstance(got, dict) else {}
    # the model names a point by key ("job") or by label ("Task"); unknown names were silently dropped before
    key_of = {p["key"]: p["key"] for p in s["points"]} | {p["label"].lower(): p["key"] for p in s["points"]}
    for k, v in (got.get("guesses") or {}).items():
        for p in s["points"]:
            if p["key"] == key_of.get(str(k).lower()) and not p["value"] and v:
                p["value"], p["guessed"] = v, True
    s["questions"] = [{"id": f"q{i + 1}", "point": key_of[str(q["point"]).lower()], "text": q["text"], "options": q["options"][:3],
                       "answer": None, "custom": None}
                      for i, q in enumerate(got.get("questions") or []) if q.get("options") and str(q.get("point")).lower() in key_of]
    s["status"] = "asking"
    next_question(s)


def next_question(s: dict):
    q = next((q for q in s["questions"] if q["answer"] is None), None)
    if q:
        if not any(m.get("question") == q["id"] for m in s["thread"]):
            msg(s, "factory", "question", question=q["id"])
        touch(s)
    else:
        s["status"] = "planning"
        touch(s)
        run(s["id"], make_plan, "plan", "writing the story")


def set_point(s: dict, key: str, value: str):
    if key == "job" and s.get("brief") is not None and not s["brief"].get("want"):
        s["brief"]["want"] = value  # they came without an idea: the use case they picked is the ask
    for p in s["points"]:
        if p["key"] == key:
            p["value"], p["guessed"] = value, False


async def make_plan(s: dict, skipped: bool = False):
    s["status"] = "planning"
    touch(s)
    s["plan"] = await brain.plan(s["notes"], {"name": s["customer"], **s["brief"]}, {p["key"]: p["value"] for p in s["points"]})
    s["plan"]["zh"] = await brain.localize_plan(s["plan"])
    s["title"] = s["plan"].get("title", "Demo")
    s["status"] = "planned"
    msg(s, "factory", "text", text=say(s, ("I filled the open points with my best guess. " if skipped else "")
        + "The demo story is ready on the right. Build it, or tell me what to change.",
        ("未确认的几项我先按最合理的情况补上了。" if skipped else "") + "演示故事线已在右侧，可以直接生成，也可以告诉我要改哪里。"))
    touch(s)


# ---------- build ----------




def _progress(s: dict, st: dict):
    def on_chars(n: int):
        st["detail"] = f"{n / 1000:.1f} KB written"
        if int(n / 1500) != st.get("tick"):  # don't write the store on every token
            st["tick"] = int(n / 1500)
            touch(s)
    return on_chars


async def produce(s: dict, write, note: str):
    """write(on_chars) -> html. Runs it with live progress, checks the result, fixes once if needed, saves a version."""
    stages = (s["build"]["stages"] if s.get("build") and note == "First build" else []) + [
        {"label": "Writing the app", "detail": "", "state": "running", "progress": 0.0, "started": now()},
        {"label": "Checking it", "detail": "Every script must load without errors", "state": "waiting", "progress": 0.0}]
    s["build"] = {"stages": stages}
    touch(s)
    write_st, check_st = stages[-2], stages[-1]
    html = await write(_progress(s, write_st))
    write_st.update(ended=now(), state="done", progress=1.0)
    check_st.update(state="running", started=now())
    touch(s)
    problem = await asyncio.to_thread(brain.check_app, html)
    if problem:
        check_st.update(ended=now(), state="done", detail=f"Found: {problem}", progress=1.0)
        fix = {"label": "Fixing it", "detail": "", "state": "running", "progress": 0.0, "started": now()}
        stages.append(fix)
        touch(s)
        html = await brain.fix_app(html, problem, _progress(s, fix))
        problem = await asyncio.to_thread(brain.check_app, html)
        fix.update(ended=now(), state="done", progress=1.0, detail="Fixed" if not problem else f"Still: {problem}")
    else:
        check_st.update(ended=now(), state="done", progress=1.0, detail="All scripts load")
    n = len(s["versions"]) + 1
    (APPS / s["id"]).mkdir(parents=True, exist_ok=True)
    (APPS / s["id"] / f"{n}.html").write_text(html)
    s["versions"].append({"n": n, "note": note, "at": now(), "kb": round(len(html) / 1000, 1)})
    s["suggestions"] = await brain.suggestions(s["plan"])
    s["status"] = "ready"
    msg(s, "factory", "result", version=n, text=note if n > 1 else say(s, "Click through it on the right. All data in it is made up.", "可以在右侧直接操作体验，里面的数据均为虚构。"))
    touch(s)


def _stage(s: dict, label: str, detail: str = "") -> dict:
    st = {"label": label, "detail": detail, "state": "running", "progress": 0.0, "started": now()}
    s["build"]["stages"].append(st)
    touch(s)
    return st


def _done(s: dict, st: dict, detail: str | None = None):
    st.update(ended=now(), state="done", progress=1.0, **({"detail": detail} if detail is not None else {}))
    touch(s)


def doc_text(sid: str, key: str) -> str:
    txt = APPS / sid / "docs" / f"{key}.txt"  # an upload: its text was read once on arrival
    if txt.exists():
        return txt.read_text()
    raw = (APPS / sid / "docs" / f"{key}.html").read_text()
    raw = re.sub(r"(?is)<(style|script|head)[^>]*>.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def docs_text(s: dict) -> str:
    return "\n\n".join(f"=== {d['name']} ===\n{doc_text(s['id'], d['key'])}" for d in s.get("docs", []))


def _pdf(src: Path):
    subprocess.run(["google-chrome", "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={src.with_suffix('.pdf')}", src.as_uri()], capture_output=True, timeout=60)


async def write_docs(s: dict):
    """The hero record's sample documents (only for paperwork demos): HTML pages + PDFs the app shows and the AI reads."""
    want = [d for d in (s["plan"].get("docs") or []) if isinstance(d, dict) and d.get("key") and d.get("name")][:3]
    if not want or s.get("docs"):
        return
    st = _stage(s, "Writing sample documents", ", ".join(d["name"] for d in want))
    folder = APPS / s["id"] / "docs"
    folder.mkdir(parents=True, exist_ok=True)
    s["plan"]["card"] = s["plan"].get("card") or await brain.hero_card(s["plan"])  # one set of numbers for every document
    pages = await asyncio.gather(*(brain.write_doc(s["customer"], s["plan"], d, s["plan"]["card"]) for d in want), return_exceptions=True)
    made = []
    for d, page in zip(want, pages):
        if isinstance(page, str) and "</html>" in page.lower():
            key = re.sub(r"[^a-z0-9_]", "", d["key"].lower())[:40] or f"doc{len(made) + 1}"
            (folder / f"{key}.html").write_text(page)
            await asyncio.to_thread(_pdf, folder / f"{key}.html")
            made.append({"key": key, "name": d["name"], "shows": d.get("shows", ""), "pdf": (folder / f"{key}.pdf").exists()})
    s["docs"] = made
    _done(s, st, f"{len(made)} of {len(want)} documents ready")


def _spec_ok(w) -> bool:
    """Trust boundary: the plan's AI steps are model output; only well-formed ones become Studio workflows."""
    try:
        return (isinstance(w["key"], str) and isinstance(w["name"], str) and 1 <= len(w["inputs"]) <= 4
                and all(isinstance(i["name"], str) for i in w["inputs"]) and 1 <= len(w["steps"]) <= 3
                and all(isinstance(x["instruction"], str) for x in w["steps"]) and isinstance(w["returns"], dict) and w["returns"])
    except (KeyError, TypeError):
        return False


async def setup_studio(s: dict, fix: list[str] | None = None):
    """Each AI step of the plan -> a real, published workflow in Agent Studio, test-run on the story's hero record
    (one at a time: the manager falls over under parallel bulk writes). fix = planted problems a first run missed."""
    specs = [w for w in (s["plan"].get("ai") or []) if _spec_ok(w)][:3]
    if fix:
        specs = [{**w, "steps": w["steps"][:-1] + [{**w["steps"][-1], "instruction": w["steps"][-1]["instruction"]
                  + "\nAlso check carefully for problems like these: " + "; ".join(fix)}]} for w in specs]
    st = _stage(s, "Fixing the AI" if fix else "Setting up Agent Studio", f"0 of {len(specs)} workflows")
    before = {w["key"]: w for w in s.get("workflows", []) if w["ok"]}
    done = [] if fix else list(before.values())  # a retry keeps what already works
    extra = docs_text(s)
    for i, spec in enumerate(specs):
        if not any(w["key"] == spec["key"] for w in done):
            for attempt in range(2):  # the Studio manager sometimes drops a connection under load
                try:
                    done.append(await asyncio.to_thread(studio.create, s["id"], s["customer"], s["title"], spec, extra))
                    break
                except Exception as e:  # one bad step must not sink the build: keep its earlier version, or the app simulates it
                    print("studio setup failed:", spec.get("key"), attempt, e, flush=True)
                    if attempt:
                        if spec["key"] in before:
                            done.append(before[spec["key"]])
                    else:
                        await asyncio.sleep(3)
        st.update(progress=(i + 1) / len(specs), detail=f"{sum(w['ok'] for w in done)} of {len(specs)} workflows ready in Customer Demos")
        touch(s)
    s["workflows"] = done
    if done and all(w.get("usage") for w in done):  # the build's own test runs are the first measurement
        s["measure"] = measured([w["usage"] for w in done], "build test run")
    _done(s, st)


async def test_story(s: dict):
    """The story check: did the AI, run on the hero record, find every planted problem? One fix round if not."""
    plants = [str(p) for p in (s["plan"].get("story") or {}).get("plants", [])][:4]
    if not plants or not s.get("workflows"):
        return
    st = _stage(s, "Testing the story", f"Hero: {s['plan']['story'].get('hero', '')}")
    found = await brain.judge(plants, "\n\n".join(w.get("test_output", "") for w in s["workflows"]))
    fixed = False
    if not all(found):
        st["detail"] = f"Missed {found.count(False)} of {len(plants)}, fixing"
        touch(s)
        await setup_studio(s, [p for p, f in zip(plants, found) if not f])
        again = await brain.judge(plants, "\n\n".join(w.get("test_output", "") for w in s["workflows"]))
        fixed, found = True, [a or b for a, b in zip(found, again)]
    s["story_test"] = {"plants": [{"text": p, "found": f} for p, f in zip(plants, found)], "fixed": fixed, "at": now()}
    _done(s, st, f"AI found {sum(found)} of {len(plants)} planted problems" + (" after one fix" if fixed else ""))


async def build_first(s: dict):
    s["build"] = {"stages": []}
    await write_docs(s)
    await setup_studio(s)
    await test_story(s)
    st = _stage(s, "Designing the look", "Layout, brand, type and the key moment, for this customer")
    s["design"] = await brain.design({"name": s["customer"], **s["brief"]}, s["plan"], bool(s.get("logo")), agent.FONTS)
    idea = re.search(r"##\s*Idea\s*\n+(.+)", s["design"])
    _done(s, st, idea[1].strip() if idea else "Direction set")
    await agent_produce(s, "Build the demo app described in task.md, following design.md and AGENTS.md.", "First build")


async def change(s: dict):
    text = s["last_change"]
    if not s.get("design"):  # built before the agent builder: keep the old one-shot path
        live = [w for w in s.get("workflows", []) if w["ok"]]
        return await produce(s, lambda cb: brain.change_app(app_html(s), text, s["plan"], live, bool(s.get("logo")), s.get("docs", []), cb), text)
    s["build"] = {"stages": []}
    await agent_produce(s, f"index.html is the current app. Apply this change, keep everything else that works, then check it and fix only "
                               f"errors (ignore other design review points): {text}", text, app_html(s))


def missing_parts(s: dict, html: str) -> list[str]:
    """Must-haves the builder can skip without any error showing: checked in the page's code, not by a model."""
    low, gaps = html.lower(), []
    if "check all" not in low:
        gaps.append('a list of all records with a working "Check all" action (task.md, Must work); any "All ..." or back '
                    "button must open that list, never just step to the previous record")
    if s.get("docs") and "upload" not in re.sub(r"<symbol[^>]*i-upload.*?</symbol>", "", low, flags=re.S):
        gaps.append('the "Upload document" button that posts to upload (task.md, Must work)')
    if any(w.get("rules") for w in s.get("workflows", []) if w["ok"]) and "checks" not in low:
        gaps.append('the "Checked by rule" list from the workflow\'s "checks" (task.md, Must work)')
    return gaps


async def agent_produce(s: dict, prompt: str, note: str, html: str | None = None):
    """The opencode agent writes (or changes) the app, walks it in Chrome and fixes what it sees; we re-walk it, then publish."""
    live = [w for w in s.get("workflows", []) if w["ok"]]
    task = brain.task_md({"name": s["customer"], **s["brief"]}, {p["key"]: p["value"] for p in s["points"]}, s["plan"], live,
                         bool(s.get("logo")), s.get("docs", []))
    await asyncio.to_thread(agent.prepare, s["id"], task, s["design"], html)
    st = _stage(s, "Building and testing", "Starting the builder")
    s["build"]["log"] = []

    def on_line(line: str):  # from the builder thread: plain updates, the poll reads them
        s["build"]["log"].append({"at": now(), "text": line})
        st["detail"] = line

    try:
        html = await asyncio.to_thread(agent.build, s["id"], prompt, on_line)
    except Exception as e:  # the builder failed outright: fall back to the one-shot writer
        print("agent build failed:", e, flush=True)
        _done(s, st, "The builder stopped; writing it directly instead")
        if html is None:
            return await produce(s, lambda cb: brain.write_app({"name": s["customer"], **s["brief"]}, {p["key"]: p["value"] for p in s["points"]},
                                                               s["plan"], live, bool(s.get("logo")), s.get("docs", []), cb), note)
        return await produce(s, lambda cb: brain.change_app(html, note, s["plan"], live, bool(s.get("logo")), s.get("docs", []), cb), note)
    checks = sum(1 for x in s["build"]["log"] if x["text"].startswith("Walked"))
    _done(s, st, f"{len(html) // 1000} KB, story walked {checks} time{'s' if checks != 1 else ''}")
    fin = _stage(s, "Final check", "Walking the story again in Chrome")
    ok, report = await asyncio.to_thread(agent.final_check, s["id"])
    gaps = missing_parts(s, html)
    if not ok or gaps:  # one more agent round with our own findings
        fin["detail"] = "Found a problem; the builder is fixing it"
        html = await asyncio.to_thread(agent.build, s["id"], "Our final check found the problems below. Fix only these, check once more, and stop when it shows no errors:\n"
                                       + "".join(f"- MISSING: {g}\n" for g in gaps) + ("" if ok else report[:3000]), on_line)
        ok, report = await asyncio.to_thread(agent.final_check, s["id"])
        gaps = missing_parts(s, html)
        ok = ok and not gaps
        report += "".join(f"\n- missing: {g}" for g in gaps)
    _done(s, fin, "Story walks with no errors" if ok else "Problems left: " + next((l for l in report.splitlines() if "FAILED" in l or l.startswith("- ")), "see log")[:120])
    n = len(s["versions"]) + 1
    (APPS / s["id"]).mkdir(parents=True, exist_ok=True)
    (APPS / s["id"] / f"{n}.html").write_text(html)
    s["versions"].append({"n": n, "note": note, "at": now(), "kb": round(len(html) / 1000, 1), "checked": ok})
    s["suggestions"] = await brain.suggestions(s["plan"])
    s["status"] = "ready"
    msg(s, "factory", "result", version=n, text=note if n > 1 else say(s, "Click through it on the right. All data in it is made up.", "可以在右侧直接操作体验，里面的数据均为虚构。"))
    touch(s)


def app_html(s: dict, n: int | None = None) -> str:
    return (APPS / s["id"] / f"{n or len(s['versions'])}.html").read_text()


# ---------- API ----------

class NewSession(BaseModel):
    notes: str = Field(min_length=3, max_length=20000)
    lang: str = Field(default="zh", pattern="^(zh|en)$")


class Answer(BaseModel):
    question: str
    option: int = Field(ge=0, le=9)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.get("/api/sessions")
async def list_sessions():
    return sorted((summary(s) for s in SESSIONS.values()), key=lambda x: -x["updated"])


@app.get("/api/sessions/{sid}")
async def read_session(sid: str):
    return {**get(sid), "now": now()}  # server clock, so the build timer is right even if the browser's clock is off


@app.post("/api/sessions")
async def create_session(body: NewSession):
    sid = uuid.uuid4().hex[:10]
    s = {
        "id": sid, "created": now(), "updated": now(), "seed": int(sid[:6], 16),
        "customer": "New customer", "title": "New demo", "status": "researching", "notes": body.notes, "retry": None,
        "brief": None, "points": [{"key": k, "label": label, "value": None, "guessed": False} for k, label in brain.POINTS],
        "questions": [], "thread": [], "plan": None, "build": None, "versions": [], "suggestions": [], "lang": body.lang,
    }
    brain.LANG.set(body.lang)
    SESSIONS[sid] = s
    msg(s, "user", "notes", text=body.notes)
    touch(s)
    run(sid, research, "research", "researching the customer")
    return s


@app.post("/api/sessions/{sid}/answer")
async def answer(sid: str, body: Answer):
    s = get(sid)
    q = next((q for q in s["questions"] if q["id"] == body.question), None)
    if s["status"] != "asking" or not q or q["answer"] is not None or body.option >= len(q["options"]):
        raise HTTPException(409, "Question not open")
    q["answer"] = body.option
    set_point(s, q["point"], q["options"][body.option]["value"])
    next_question(s)
    return s


@app.post("/api/sessions/{sid}/skip")
async def skip(sid: str):
    s = get(sid)
    if s["status"] != "asking":
        raise HTTPException(409, "Nothing to skip")
    for q in s["questions"]:
        if q["answer"] is None:
            q["answer"] = 0
            set_point(s, q["point"], q["options"][0]["value"])
    s["status"] = "planning"
    touch(s)
    run(sid, lambda s: make_plan(s, skipped=True), "plan", "writing the story")
    return s


@app.post("/api/sessions/{sid}/build")
async def build(sid: str):
    s = get(sid)
    if s["status"] != "planned":
        raise HTTPException(409, "Not ready to build")
    s["status"] = "building"
    msg(s, "factory", "build", text=say(s, "Building it now. Watch it on the right.", "开始生成，右侧可以看到进度。"))
    touch(s)
    run(sid, build_first, "build", "building the app")
    return s


@app.post("/api/sessions/{sid}/retry")
async def retry(sid: str):
    s = get(sid)
    step = s.get("retry")
    if s["status"] != "stopped" or not step:
        raise HTTPException(409, "Nothing to retry")
    s["retry"] = None
    if step == "research":
        s["status"] = "researching"
        run(sid, research, "research", "researching the customer")
    elif step == "ask":
        s["status"] = "asking"
        run(sid, ask, "ask", "agreeing the demo")
    elif step == "plan":
        s["status"] = "planning"
        run(sid, make_plan, "plan", "writing the story")
    else:
        s["status"] = "changing" if s["versions"] else "building"
        run(sid, change if s["versions"] else build_first, "build", "building the app")
    touch(s)
    return s


@app.post("/api/sessions/{sid}/message")
async def message(sid: str, body: Message):
    s = get(sid)
    text = body.text.strip()
    if s["status"] == "choosing":  # their own use case instead of one of the ideas
        s["idea"] = -1
        await choose_idea(s, text, text)
        return s
    if s["status"] == "asking":  # a typed answer to the open question
        q = next((q for q in s["questions"] if q["answer"] is None), None)
        if not q:
            raise HTTPException(409, "No open question")
        msg(s, "user", "text", text=text)
        q["answer"], q["custom"] = -1, text
        set_point(s, q["point"], text[:80])
        next_question(s)
        return s
    if s["status"] not in ("planned", "ready"):
        raise HTTPException(409, "Busy")
    msg(s, "user", "text", text=text)
    if s["status"] == "planned":
        s["status"] = "planning"
        touch(s)

        async def revise(s):
            r = await brain.revise_plan(s["plan"], text)
            s["plan"] = r.get("plan") or s["plan"]
            s["plan"]["zh"] = await brain.localize_plan(s["plan"])
            s["title"] = s["plan"].get("title", s["title"])
            s["status"] = "planned"
            msg(s, "factory", "text", text=r.get("reply") or say(s, "Updated the story.", "故事线已更新。"))
            touch(s)
        run(sid, revise, "plan", "changing the story")
        return s
    s["status"], s["last_change"] = "changing", text
    msg(s, "factory", "build", text=say(s, f"Making v{len(s['versions']) + 1}.", f"正在生成 v{len(s['versions']) + 1}。"))
    touch(s)
    run(sid, change, "build", "changing the app")
    return s


class Pick(BaseModel):
    index: int = Field(ge=0, le=2)


@app.post("/api/sessions/{sid}/idea")
async def pick_idea(sid: str, body: Pick):
    s = get(sid)
    if s["status"] != "choosing" or body.index >= len(s.get("ideas") or []):
        raise HTTPException(409, "Not choosing a use case")
    i = s["ideas"][body.index]
    s["idea"] = body.index
    await choose_idea(s, i["title"], i.get("what") or i.get("problem", ""))
    return s


@app.delete("/api/sessions/{sid}")
async def delete(sid: str):
    if get(sid)["status"] in ("researching", "planning", "building", "changing"):
        raise HTTPException(409, "Still working on this demo: delete it when it is done")
    s = SESSIONS[sid]
    for w in s.get("workflows", []):  # its Studio workflows go with it; on failure keep the demo so it can be retried
        try:
            await asyncio.to_thread(studio.delete, "workflows", w["id"])
        except Exception as e:
            raise HTTPException(502, f"Could not delete {w['name']} in Agent Studio: {str(e)[:150]}")
    del SESSIONS[sid]
    shutil.rmtree(APPS / sid, ignore_errors=True)
    shutil.rmtree(agent.WORK / sid, ignore_errors=True)  # the builder's working copy
    save()
    return {"ok": True}


# The built app is generated code: it may run its own scripts but can't load or send anything.
# Only same-origin calls: its own api/<key> (proxied to Agent Studio below) and the logo.
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob: 'self'; font-src data: 'self'; connect-src 'self'; frame-src 'self'"
ICONS = (Path(__file__).parent / "skills" / "icons.svg").read_text()
LOGO_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/svg+xml": "svg"}
def measured(runs: list[list[dict]], how: str) -> dict:
    """One case = every AI step of the demo once. runs = the model calls of each step, as Studio counted them."""
    calls = [c for r in runs for c in r]
    return {"steps": len(runs), "calls": len(calls), "in_avg": round(sum(c["in"] for c in calls) / len(calls)),
            "in_max": max(c["in"] for c in calls), "out_avg": round(sum(c["out"] for c in calls) / len(calls)),
            "tokens": sum(c["in"] + c["out"] for c in calls), "how": how, "at": now()}


@app.post("/api/sessions/{sid}/measure")
async def measure(sid: str):
    """Run each AI step once on the story's hero record and keep the tokens Agent Studio reports."""
    s = get(sid)
    specs = {w["key"]: w for w in (s.get("plan") or {}).get("ai") or [] if isinstance(w, dict)}
    flows = [w for w in s.get("workflows", []) if w["ok"] and w["key"] in specs]
    if not flows:
        raise HTTPException(409, "This demo has no AI steps in Agent Studio to measure")
    extra = docs_text(s)
    runs = []
    for w in flows:
        async with STUDIO_SLOTS:
            out = await asyncio.to_thread(studio.run, w, studio.test_values(specs[w["key"]], w["inputs"], extra))
        if out.get("usage"):
            runs.append(out["usage"])
    if not runs:
        raise HTTPException(502, "Agent Studio did not report token counts")
    s["measure"] = measured(runs, "measured run")
    touch(s)
    return s


@app.get("/api/sizing/models")
async def sizing_models():
    return sizing.models()


class SizeAsk(BaseModel):
    model: str = Field(max_length=60)
    cases_day: int = Field(ge=1, le=10_000_000)
    peak_pct: float = Field(ge=1, le=100)
    speed: str = Field(pattern="^(fast|normal|batch|custom)$")
    ttft_s: float | None = Field(default=None, gt=0, le=600)  # custom targets
    tpot_ms: float | None = Field(default=None, gt=0, le=1000)
    npu: str = Field(default="A3", pattern="^(A2|A3)$")  # which card the page shows; both are always sized


@app.post("/api/sessions/{sid}/size")
async def size(sid: str, body: SizeAsk):
    s = get(sid)
    m = s.get("measure")
    if not m:
        raise HTTPException(409, "Measure the demo first")
    if body.model not in sizing.models():
        raise HTTPException(400, "No benchmark for that model")
    if body.speed == "custom":
        ttft, tpot, room = (body.ttft_s * 1000 if body.ttft_s else None), body.tpot_ms, sizing.HEADROOM["normal"]
    else:
        (ttft, tpot), room = sizing.SPEED[body.speed], sizing.HEADROOM[body.speed]
    peak_calls = body.cases_day * body.peak_pct / 100 * m["calls"]
    s["sizing"] = {"ask": body.model_dump(), "peak_calls_hour": round(peak_calls), "ttft_ms": ttft, "tpot_ms": tpot,
                   "headroom": room, **sizing.size(body.model, m["in_max"], m["out_avg"], peak_calls, ttft, tpot, room)}
    touch(s)
    return s


async def video_spec(s: dict) -> dict:
    """Title card, the builder's tested story walk with one narrated subtitle per step, end card with the on-prem answer."""
    plan, n = s["plan"] or {}, len(s["versions"])
    walk = agent.WORK / s["id"] / "walk.json"
    steps = json.loads(walk.read_text()) if walk.exists() else []
    if steps:
        t = s.get("story_test") or {}
        lines = await brain.narrate(plan, steps, [x["text"] for x in t.get("plants", []) if x.get("found")] if t.get("plants") else None)
        steps = [{**st, "caption": ln} for st, ln in zip(steps, lines)] if lines else steps
    else:  # no tested walk (older builds): one subtitle per scene over the app
        steps = [{"hold": 4000, "caption": c.get("title")} for c in plan.get("scenes") or []]
    z = s.get("sizing") or {}
    a = next((x for x in z.get("answers") or [] if x["gen"] == z.get("ask", {}).get("npu", "A3")), None)
    shown = plan.get("zh") or plan if s.get("lang") == "zh" else plan  # the cards in the session's language
    title, who = shown.get("title", s["title"]), shown.get("for") or s["customer"]
    end = ([f"{a['cards']} × {a['npu']}", say(s, f"On-prem at {s['customer']}", f"{s['customer']} 本地部署")] if a
           else [title, say(s, "Built on openJiuwen Agent Studio", "基于 openJiuwen Agent Studio 构建")])
    return {"url": f"http://127.0.0.1:8604/d/{s['id']}/{n}", "title": [title, who[:1].upper() + who[1:]], "end": end, "steps": steps, "n": n}


async def record_video(s: dict):
    tmp = APPS / s["id"] / "video_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    n = len(s["versions"])
    try:
        spec = await video_spec(s)
        (tmp / "spec.json").write_text(json.dumps(spec))
        r = await asyncio.to_thread(subprocess.run, [str(agent.BASE / "bin" / "node"), str(Path(__file__).parent / "video.mjs"), str(tmp / "spec.json"), str(tmp / "rec")],
                                    capture_output=True, text=True, timeout=900)
        if r.returncode:
            raise RuntimeError(r.stderr.strip().splitlines()[-1][:200] if r.stderr.strip() else "recorder failed")
        problems = json.loads(r.stdout.strip().splitlines()[-1])["problems"]
        await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp / "rec" / "raw.webm"), "-c:v", "libx264",
                                                 "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(APPS / s["id"] / "video.mp4")], check=True, timeout=300)
        s["video"] = {"state": "ready", "n": n, "at": now(), "problems": problems}
    except Exception as e:
        s["video"] = {"state": "failed", "n": n, "at": now(), "error": f"{type(e).__name__}: {str(e)[:160]}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        touch(s)


@app.post("/api/sessions/{sid}/video")
async def make_video(sid: str):
    s = get(sid)
    if s["status"] != "ready" or not s["versions"]:
        raise HTTPException(409, "Build the demo first")
    if (s.get("video") or {}).get("state") == "recording":
        raise HTTPException(409, "Already recording")
    s["video"] = {"state": "recording", "n": len(s["versions"]), "at": now()}
    t = asyncio.create_task(record_video(s))
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)
    touch(s)
    return s


@app.get("/d/{sid}/video.mp4")
def video_file(sid: str):
    get(sid)
    f = APPS / sid / "video.mp4"
    if not f.exists():
        raise HTTPException(404, "No video yet")
    return FileResponse(f, media_type="video/mp4", filename=f"{SESSIONS[sid]['customer']} demo.mp4", content_disposition_type="inline")


STUDIO_SLOTS = asyncio.Semaphore(2)  # ModelArts allows ~4 requests/s; a demo clicked fast must not trip it


@app.post("/api/sessions/{sid}/logo")
async def upload_logo(sid: str, file: UploadFile):
    s = get(sid)
    data = await file.read(1_000_001)
    if file.content_type not in LOGO_TYPES or not data or len(data) > 1_000_000:
        raise HTTPException(400, "Send a PNG, JPG, WebP or SVG image under 1 MB")
    (APPS / sid).mkdir(parents=True, exist_ok=True)
    for old in (APPS / sid).glob("logo.*"):
        old.unlink()
    (APPS / sid / f"logo.{LOGO_TYPES[file.content_type]}").write_bytes(data)
    s["logo"] = file.content_type
    msg(s, "user", "logo", text=file.filename or "logo")
    if s["status"] == "ready":  # already built: make a version that uses it
        s["status"], s["last_change"] = "changing", "Use the customer's logo in the top bar"
        msg(s, "factory", "build", text=say(s, f"Got the logo. Making v{len(s['versions']) + 1} with it.", f"已收到 Logo，正在生成带 Logo 的 v{len(s['versions']) + 1}。"))
        run(sid, change, "build", "changing the app")
    else:
        msg(s, "factory", "text", text=say(s, "Got the logo. The app will use it.", "已收到 Logo，生成时会用上。"))
    touch(s)
    return s


@app.get("/d/{sid}/logo")
def logo(sid: str):
    s = get(sid)
    f = next((APPS / sid).glob("logo.*"), None) if s.get("logo") else None
    if not f:
        raise HTTPException(404, "No logo")
    # an SVG opened directly must not run scripts on this origin
    return FileResponse(f, media_type=s["logo"], headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
                                                          "X-Content-Type-Options": "nosniff"})


CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST", "Access-Control-Allow-Headers": "Content-Type"}


@app.options("/d/{sid}/api/{key}")
def demo_ai_preflight(sid: str, key: str):
    return Response(status_code=204, headers=CORS)


SHEET = """<style>@media screen { html { background: #E9E7E4; }
body { box-sizing: border-box; width: min(210mm, calc(100% - 32px)); min-height: 297mm; margin: 16px auto !important;
padding: 14mm !important; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 8px 24px rgba(0,0,0,.08); } }</style>"""


@app.get("/d/{sid}/docs/{name}")
def demo_doc(sid: str, name: str):
    get(sid)
    m = re.fullmatch(r"([a-z0-9_]{1,40})\.(html|pdf)", name)
    f = APPS / sid / "docs" / name if m else None
    if not f or not f.exists():
        raise HTTPException(404, "No such document")
    if m[2] == "pdf":
        return FileResponse(f, media_type="application/pdf")
    # the model writes margins for print only (@page); on screen show it as a sheet of paper, never edge to edge
    page = re.sub(r"(?i)</head>", SHEET + "</head>", f.read_text(), count=1)
    return HTMLResponse(page, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"})


@app.post("/d/{sid}/api/{key}")
async def demo_ai(sid: str, key: str, req: Request):
    """The demo app's AI button: runs that step's workflow in Agent Studio and returns its JSON result."""
    s = get(sid)
    w = next((w for w in s.get("workflows", []) if w["key"] == key and w["ok"]), None)
    if not w:
        raise HTTPException(404, "No such AI step")
    try:
        body = await req.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Send a JSON object")
    values = body.get("inputs") if isinstance(body.get("inputs"), dict) else body
    want_docs = values.pop("_docs", None) if isinstance(values, dict) else None
    vals = {k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in values.items()}
    if isinstance(want_docs, list) and w["inputs"]:  # the hero's documents: their text goes to the AI with the record
        keys = {d["key"]: d["name"] for d in s.get("docs", []) + s.get("uploads", [])}
        text = "\n\n".join(f"=== {keys[k]} ===\n{doc_text(sid, k)}" for k in want_docs if k in keys)
        if text:
            vals[w["inputs"][0]] = (vals.get(w["inputs"][0], "") + "\n\n" + text).strip()
    cache_f = APPS / sid / "ai_cache.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    ck = hashlib.sha256(json.dumps([w["id"], w["version"], vals], sort_keys=True).encode()).hexdigest()[:24]
    if ck in cache:  # a rehearsed record answers at once in the meeting
        return JSONResponse({**cache[ck], "cached": True}, headers=CORS)
    async with STUDIO_SLOTS:
        try:
            out = await asyncio.to_thread(studio.run, w, vals)
        except Exception as e:
            print("studio run failed:", key, e, flush=True)
            out = {"ok": False, "error": "Agent Studio did not answer"}
    if out.get("ok") and out.get("result") is not None:
        cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}  # re-read: parallel runs of Check all
        cache[ck] = out
        cache_f.write_text(json.dumps(cache, ensure_ascii=False))
    return JSONResponse(out, headers=CORS)


UPLOAD_TYPES = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "text/plain": "txt",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx"}


def _pdf_pages(f: Path) -> tuple[str, list[bytes]]:
    """A PDF's own text and its first 5 pages as PNGs (for the viewer, and to read a scan)."""
    import pdfplumber
    with pdfplumber.open(f) as pdf:
        text = "\n\n".join(pg.extract_text() or "" for pg in pdf.pages[:20])
    subprocess.run(["pdftoppm", "-png", "-r", "110", "-l", "5", f, f.with_suffix("")], capture_output=True, timeout=60)
    pngs = sorted(f.parent.glob(f.stem + "-*.png"))
    out = [x.read_bytes() for x in pngs]
    for x in pngs:
        x.unlink()
    return text, out


def _docx_text(f: Path) -> str:
    import docx
    d = docx.Document(f)
    return "\n".join([p.text for p in d.paragraphs] + [" | ".join(c.text for c in r.cells) for tb in d.tables for r in tb.rows])


@app.post("/d/{sid}/upload")
async def demo_upload(sid: str, file: UploadFile):
    """A document the presenter brings into the demo: kept beside the sample documents, its text read once (photos and
    scans by the model's vision), so the AI steps take it like any other document via "_docs"."""
    s = get(sid)
    data = await file.read(10_000_001)
    ext = UPLOAD_TYPES.get(file.content_type or "")
    if not ext or not data or len(data) > 10_000_000:
        raise HTTPException(400, "Send a PDF, Word file, text file or photo under 10 MB")
    folder = APPS / sid / "docs"
    folder.mkdir(parents=True, exist_ok=True)
    key = "up_" + uuid.uuid4().hex[:8]
    src = folder / f"{key}.{ext}"
    src.write_bytes(data)
    pages, text = [], ""
    try:
        if ext == "pdf":
            text, pngs = await asyncio.to_thread(_pdf_pages, src)
            pages = [("image/png", b) for b in pngs]
        elif ext == "docx":
            text = await asyncio.to_thread(_docx_text, src)
        elif ext == "txt":
            text = data.decode("utf-8", "replace")
        else:
            pages = [(file.content_type, data)]
        urls = [f"data:{m};base64,{base64.b64encode(b).decode()}" for m, b in pages]
        if len(text.strip()) < 40 and urls:  # a photo or a scanned PDF: no text layer, so the model reads the pages
            async with STUDIO_SLOTS:
                text = await brain.read_images(urls)
    except Exception as e:
        print("upload read failed:", file.filename, e, flush=True)
        raise HTTPException(422, "Could not read that file")
    if not text.strip():
        raise HTTPException(422, "No text found in that file")
    name = (file.filename or "Uploaded document").rsplit("/", 1)[-1][:80]
    body = "".join(f'<img src="{u}" style="width:100%;display:block;margin:0 0 8mm">' for u in urls) if urls \
        else "".join(f"<p>{htmllib.escape(x)}</p>" for x in text.splitlines() if x.strip())
    (folder / f"{key}.html").write_text(f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{htmllib.escape(name)}</title>'
                                        f'<style>body{{font:14px/1.5 sans-serif;color:#222}}p{{margin:0 0 .6em}}</style></head><body>{body}</body></html>')
    (folder / f"{key}.txt").write_text(text[:30000])  # ponytail: long files cut, the workflow input has a limit
    if ext != "pdf":
        src.unlink()
    s.setdefault("uploads", []).append({"key": key, "name": name, "pdf": ext == "pdf"})
    touch(s)
    return JSONResponse({"ok": True, "key": key, "name": name, "pdf": ext == "pdf", "chars": len(text)}, headers=CORS)


@app.get("/d/fonts/{name}")
def demo_font(name: str):
    if not re.fullmatch(r"[a-z0-9-]{1,40}\.woff2", name) or not (agent.BASE / "fonts" / name).exists():
        raise HTTPException(404, "No such font")
    # the app runs in a sandboxed (opaque-origin) frame, so a font is a cross-origin fetch
    return FileResponse(agent.BASE / "fonts" / name, media_type="font/woff2", headers={**CORS, "Cache-Control": "max-age=86400"})


def _page(html: str) -> HTMLResponse:
    # the design guide's icon set, as hidden <symbol>s the app uses with <use href="#i-NAME">
    i = html.lower().find("<body")
    j = html.find(">", i) + 1 if i >= 0 else 0
    return HTMLResponse(html[:j] + ICONS + html[j:], headers={"Content-Security-Policy": CSP})


@app.get("/d/{sid}/draft")
def demo_draft(sid: str):
    """What the builder agent is working on, for its own Chrome walk."""
    get(sid)
    f = agent.WORK / sid / "index.html"
    if not f.exists():
        raise HTTPException(404, "No draft")
    return _page(f.read_text())


@app.get("/d/{sid}/{n}")
def demo(sid: str, n: int):
    s = get(sid)
    if not 1 <= n <= len(s["versions"]):
        raise HTTPException(404, "No such version")
    return _page(app_html(s, n))


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() and DIST in f.resolve().parents else DIST / "index.html")
