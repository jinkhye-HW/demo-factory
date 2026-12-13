"""The app builder: an opencode agent (DeepSeek) that writes the demo app, walks it in Chrome like a presenter,
looks at the screenshots and fixes what it sees, until it walks cleanly.

  prepare(sid, task, design, html=None) -> Path   the agent's folder /opt/dfbuild/work/<sid>
  build(sid, prompt, on_line) -> str              runs opencode there; returns the finished index.html
  final_check(sid) -> (ok, report)                our own re-walk of the agent's story walk, no design review

Isolation: opencode runs as the unprivileged claudeuser with only its folder to write in, bash denied, web denied.
Its one extra tool is `check` (check.mjs: headless Chrome against /d/<sid>/draft, then a DeepSeek look at the shots)."""
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

BASE = Path("/opt/dfbuild")  # owned by claudeuser (uid 1000); /root is closed to it
WORK = BASE / "work"
UID = 1000
IDLE = 10 * 60  # no limit on a working build; only a builder silent this long is stuck
SKILLS = Path(__file__).parent / "skills"

FONTS = {  # the shelf the app may use, served at /d/fonts/<file>; all SIL Open Font License
    "inter": "Inter: neutral, precise UI sans", "manrope": "Manrope: modern geometric, friendly",
    "dm-sans": "DM Sans: soft geometric, calm", "plus-jakarta-sans": "Plus Jakarta Sans: contemporary, warm (designed in Jakarta)",
    "ibm-plex-sans": "IBM Plex Sans: engineered, corporate, serious", "public-sans": "Public Sans: plain, institutional",
    "instrument-sans": "Instrument Sans: crisp, editorial", "figtree": "Figtree: friendly, approachable",
    "space-grotesk": "Space Grotesk: technical, distinctive headings", "source-serif-4": "Source Serif 4: reading serif, trustworthy",
    "fraunces": "Fraunces: expressive display serif, for big headings only", "jetbrains-mono": "JetBrains Mono: IDs, amounts, codes",
}

CHECK_TOOL = '''import { tool } from "@opencode-ai/plugin"
import { writeFileSync, existsSync } from "fs"
import { spawnSync } from "child_process"
export default tool({
  description: "Open index.html in Chrome at 1280x800, walk it like the presenter (your steps, in order), screenshot every step into shots/, report script/network errors, tiny text and fonts, then a design lead looks at the screenshots and lists what to fix. Call it after every round of changes.",
  args: {
    steps: tool.schema.string().describe('JSON array walking the story, e.g. [{"click":"Seri Murni Furniture","note":"open the hero case"},{"click":"Run AI check","wait":500},{"waitfor":"a label your page always shows with the result (e.g. a rule name), not AI wording","ms":45000,"note":"AI result"}]. A step is {"click": visible text} or {"click": label, "css": selector} or {"type": text, "css": selector} or {"waitfor": text, "ms": timeout}; optional "note" names the screenshot.'),
  },
  async execute(args, ctx) {
    const dir = process.cwd()
    try { JSON.parse(args.steps) } catch (e) { return "steps is not valid JSON: " + e }
    writeFileSync(dir + "/steps.json", args.steps)
    // the design review comes once, on the first walk; after that only errors, so the build ends (a build ran
    // 12 review rounds / 42 min when every check carried a fresh review)
    const reviewed = existsSync(dir + "/.reviewed")
    const r = spawnSync("/opt/dfbuild/bin/node", ["/opt/dfbuild/check.mjs", dir, dir + "/steps.json", ...(reviewed ? ["--no-review"] : [])], { encoding: "utf8", timeout: 240000 })
    const out = (r.stdout || "") + (r.stderr ? "\\n" + r.stderr.slice(-1500) : "")
    const clean = out.includes("No script or network errors.") && !out.includes("STEP FAILED")
    if (!reviewed) writeFileSync(dir + "/.reviewed", "1")  // one review per build, clean walk or not
    return out + (clean && reviewed ? "\\n\\nNo errors and the design review was already done: the app is finished. Stop now." : "")
  },
})
'''


def _config() -> dict:
    model = "deepseek-v4.1-flash-1017"
    return {
        "$schema": "https://opencode.ai/config.json",
        "provider": {"modelarts": {"npm": "@ai-sdk/openai-compatible", "name": "ModelArts MaaS",
                                   "options": {"baseURL": "{env:MODELARTS_BASE_URL}", "apiKey": "{env:MODELARTS_API_KEY}"},
                                   "models": {model: {"name": model, "tool_call": True, "reasoning": False, "attachment": True,
                                                      "options": {"thinking": {"type": "disabled"}},  # design.md did the thinking; writing is 3x faster
                                                      "modalities": {"input": ["text", "image"], "output": ["text"]},
                                                      "limit": {"context": 128000, "output": 32000}}}}},
        "model": f"modelarts/{model}",
        "permission": {"edit": "allow", "bash": "deny", "webfetch": "deny", "external_directory": "deny",
                       "task": "deny"},  # sub-agents spent ~4 min probing the API; task.md now carries an example reply
    }


def _own(p: Path):
    for x in [p, *p.rglob("*")]:
        os.chown(x, UID, UID)


def prepare(sid: str, task: str, design: str, html: str | None = None) -> Path:
    d = WORK / sid
    shutil.rmtree(d, ignore_errors=True)
    (d / ".opencode" / "tool").mkdir(parents=True)
    (d / ".opencode" / "tool" / "check.ts").write_text(CHECK_TOOL)
    (d / "opencode.json").write_text(json.dumps(_config(), indent=1))
    (d / ".sid").write_text(sid)
    fonts = "; ".join(f"{k}.woff2 ({v})" for k, v in FONTS.items())
    (d / "AGENTS.md").write_text((SKILLS / "builder.md").read_text().replace("__FONTS__", fonts) + "\n" + (SKILLS / "app-design.md").read_text())
    (d / "task.md").write_text(task)
    (d / "design.md").write_text(design)
    if html:
        (d / "index.html").write_text(html)
    _own(d)
    return d


def _env() -> dict:
    keep = {k: os.environ[k] for k in ("MODELARTS_BASE_URL", "MODELARTS_API_KEY")}
    return {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(BASE / "home"), "NODE_PATH": str(BASE / "node_modules"),
            "DF_BASE": "http://127.0.0.1:8604", **keep}


def _line(ev: dict) -> str | None:
    """One readable activity line from an opencode JSON event, or None."""
    part = ev.get("part") or {}
    if ev.get("type") != "tool_use" and part.get("type") != "tool":
        return None
    tool, st = part.get("tool", ""), (part.get("state") or {})
    inp = st.get("input") or {}
    if st.get("status") not in (None, "completed", "error"):
        return None
    f = Path(str(inp.get("filePath", ""))).name
    if tool == "check":
        out = str(st.get("output", ""))
        if not out.startswith("Walked"):
            return "Story check could not run"
        errs = "found errors" if "ERRORS (" in out or "STEP FAILED" in out else "no errors"
        verdict = "; design review: ready" if "VERDICT: SHIP" in out else "; design review: changes needed" if "VERDICT" in out else ""
        return f"Walked the story in Chrome: {errs}{verdict}"
    if tool == "write":
        return f"Wrote {f}"
    if tool == "edit":
        return f"Fixed {f}"
    if tool == "read" and "shots/" in str(inp.get("filePath", "")):
        return f"Looked at screenshot {f}"
    return None


def build(sid: str, prompt: str, on_line) -> str:
    d = WORK / sid
    p = subprocess.Popen([str(BASE / "bin" / "opencode"), "run", "--format", "json", prompt], cwd=d, env=_env(), user=UID, group=UID, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=open(d / "opencode.err", "w"), text=True)
    last = [time.time()]

    def watchdog():
        while p.poll() is None:
            if time.time() - last[0] > IDLE:
                p.kill()
                on_line("Stopped: the builder went silent for 10 minutes")
                return
            time.sleep(5)
    threading.Thread(target=watchdog, daemon=True).start()
    with open(d / "events.jsonl", "w") as log:
        for raw in p.stdout:
            last[0] = time.time()
            log.write(raw)
            try:
                line = _line(json.loads(raw))
            except ValueError:
                continue
            if line:
                on_line(line)
            if "Stop now" in raw and '"tool":"check"' in raw.replace(" ", ""):  # a clean, reviewed walk: index.html is
                p.terminate()  # exactly what passed; edits after it would go unchecked
                break
    p.wait()
    f = d / "index.html"
    if not f.exists():
        raise RuntimeError("the builder did not write the app")
    return f.read_text()


def final_check(sid: str) -> tuple[bool, str]:
    d = WORK / sid
    if not (d / "walk.json").exists():
        return False, "the builder never walked the story"
    r = subprocess.run([str(BASE / "bin" / "node"), str(BASE / "check.mjs"), str(d), str(d / "walk.json"), "--no-review"], cwd=d, env=_env(),
                       user=UID, group=UID, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
    out = r.stdout + r.stderr[-500:]
    broken = ("JS error:", "console:", "- HTTP ", "STEP FAILED", "CRASHED")  # style findings don't block publishing
    return not any(b in out for b in broken), out
