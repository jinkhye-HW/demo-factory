"""Film the Demo Factory walkthrough for the competition video, ONE ACT PER RUN (make_video.py joins them).
Screen :97 (1920x1080) = a real Chrome, kiosk, 125% (CSS 1536x864), filmed by ffmpeg x11grab. UI in Chinese.
  ACT=notes  paste the meeting notes, research, brief, three ideas           (new session -> recording/sid.txt)
  ACT=story  pick the first idea, answer the one question, the story
  ACT=build  build it (long: fast-forwarded in the edit)
  ACT=app    the built app, walked like a presenter (the builder's tested walk)
  ACT=onprem the on-prem sizing
  ACT=video  record the demo video, play a few seconds
Each act writes recording/<act>/screen.mkv + marks.jsonl (t, kind, sub). A mark with sub starts that subtitle.
Usage: ACT=notes /root/openjiuwen/swarm-demo/.venv/bin/python record.py"""
import json, os, pathlib, re, shutil, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
APP = HERE.parent
BASE = "http://127.0.0.1:8604"
ACT = os.environ.get("ACT", "")
assert ACT in ("notes", "story", "build", "app", "onprem", "video", "studio"), "ACT=notes|story|build|app|onprem|video|studio"
OUT = HERE / "recording" / ACT
SCALE, DISPLAY = 1.25, ":97"


def api(path, body=None):
    req = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json"}, method="POST" if body is not None else "GET")
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def sid():
    return (HERE / "recording" / "sid.txt").read_text().strip()


def wait_for(cond, timeout, every=2):
    end = time.time() + timeout
    while time.time() < end:
        s = api(f"/sessions/{sid()}")
        if cond(s):
            return s
        time.sleep(every)
    raise TimeoutError(f"{ACT}: waited {timeout}s")


marks = []
def mark(kind, sub=None, **kw):
    marks.append({"t": time.time(), "kind": kind, "sub": sub, **kw})
    (OUT / "marks.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in marks))


# a visible pointer: kiosk Chrome is filmed without the real cursor
POINTER = """(() => { if (window.__ptr) return; const add = () => { if (!document.body) return setTimeout(add, 50);
  const d = document.createElement('div'); d.id = '__ptr';
  d.style.cssText = 'position:fixed;left:-40px;top:-40px;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;background:rgba(207,59,77,.28);border:2px solid #CF3B4D;z-index:2147483647;pointer-events:none;transition:left .55s ease,top .55s ease,transform .15s';
  document.body.appendChild(d); window.__ptr = d; }; add(); })()"""


def tap(page, loc, after=1.2):
    loc.scroll_into_view_if_needed()
    b = loc.bounding_box()
    page.evaluate(POINTER)
    page.evaluate("([x, y]) => { const d = window.__ptr; if (d) { d.style.left = x + 'px'; d.style.top = y + 'px'; } }", [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
    time.sleep(0.75)
    page.evaluate("() => { const d = window.__ptr; if (d) { d.style.transform = 'scale(.7)'; setTimeout(() => d.style.transform = '', 180) } }")
    loc.click()
    time.sleep(after)


def glide(page, total, secs):
    """Scroll the factory stage smoothly so a long sheet is read top to bottom."""
    steps = max(1, int(secs / 0.05))
    for _ in range(steps):
        page.evaluate(f"document.querySelector('.stage')?.scrollBy(0, {total / steps})")
        time.sleep(0.05)


# ---------- screen + recorder ----------
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
xvfb = subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", "1920x1080x24", "-nolisten", "tcp"], stderr=subprocess.DEVNULL)
time.sleep(1.5)
os.environ["DISPLAY"] = DISPLAY
rec = None
try:
    with sync_playwright() as p:
        prof = OUT / "profile"; (prof / "Default").mkdir(parents=True)
        (prof / "Default" / "Preferences").write_text('{"translate": {"enabled": false}}')
        ctx = p.chromium.launch_persistent_context(prof, headless=False, no_viewport=True, executable_path="/usr/bin/google-chrome", args=[
            "--kiosk", "--window-position=0,0", "--window-size=1536,864", f"--force-device-scale-factor={SCALE}", "--lang=zh-CN",
            "--test-type", "--no-first-run", "--hide-crash-restore-bubble", "--autoplay-policy=no-user-gesture-required"])
        page = ctx.pages[0]
        page.add_init_script("localStorage.setItem('df.lang', 'zh'); localStorage.setItem('df.rail', '1')")
        page.add_init_script(POINTER)
        if ACT == "studio":  # Agent Studio console: the space and the workflow list are picked before filming starts
            page.goto("http://127.0.0.1/openjiuwen/", wait_until="networkidle"); time.sleep(2)
            if not page.locator("#select-template").is_visible():
                page.mouse.click(30, 864 - 50); time.sleep(1)  # the menu starts collapsed: its toggle sits bottom-left
            page.locator("#select-template").click(); time.sleep(0.8)
            page.locator(".ant-select-item", has_text="Customer Demos").first.click(); time.sleep(1.5)
            page.get_by_text("智能体管理", exact=True).first.click(); time.sleep(2)
            page.get_by_text("工作流", exact=True).first.click(); time.sleep(2)
        else:
            page.goto(BASE + ("/#/" if ACT == "notes" else f"/#/s/{sid()}"))
        time.sleep(3)
        rec = subprocess.Popen(["ffmpeg", "-nostdin", "-y", "-f", "x11grab", "-framerate", "25", "-draw_mouse", "0", "-video_size", "1920x1080",
                                "-i", DISPLAY, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", str(OUT / "screen.mkv")],
                               stderr=(OUT / "ffmpeg.log").open("w"))
        time.sleep(1.5)
        mark("start")
        tab = lambda name: page.get_by_role("button", name=name, exact=True)  # noqa: E731 the step track

        if ACT == "notes":
            box = page.locator("#notes")
            mark("paste", "会后，把客户会议纪要贴进来")
            tap(page, box, 0.4)
            box.fill((HERE / "notes.txt").read_text().strip())
            time.sleep(3.5)
            tap(page, page.get_by_role("button", name="开始"), 1.0)
            page.wait_for_url(re.compile(r"/s/\w+"), timeout=30000)
            new = re.search(r"/s/(\w+)", page.url)[1]
            (HERE / "recording" / "sid.txt").write_text(new)
            mark("research", "先联网检索这家客户")
            s = wait_for(lambda s: s["status"] not in ("researching",) and (s.get("ideas") or s["status"] != "researching"), 240)
            wait_for(lambda s: s["status"] in ("choosing", "asking", "planned"), 240)
            mark("ready")
            time.sleep(1.5)
            tap(page, tab("客户概况"), 1.0)
            mark("brief", "客户概况：调研发现和会议要点，附来源")
            time.sleep(5)
            glide(page, 500, 3)
            time.sleep(2.5)
            if api(f"/sessions/{sid()}").get("ideas"):
                tap(page, tab("场景建议"), 1.0)
                mark("ideas", "纪要没写具体场景，于是给出三个候选")
                time.sleep(5)
                mark("ideas2", "每个都有客户公开资料佐证")
                glide(page, 600, 4)
                time.sleep(3)

        elif ACT == "story":
            s = api(f"/sessions/{sid()}")
            if s["status"] == "choosing":
                tap(page, tab("场景建议"), 1.0)
                page.evaluate("document.querySelector('.stage')?.scrollTo(0, 0)")
                time.sleep(1)
                pick = page.get_by_role("button", name="就选这个").first
                mark("pick", "选第一个场景")
                tap(page, pick, 1.0)
            q = wait_for(lambda s: s["status"] in ("asking", "planning", "planned"), 180)
            first = True
            while api(f"/sessions/{sid()}")["status"] == "asking":
                s = wait_for(lambda s: s["status"] != "asking" or any(x["answer"] is None for x in s["questions"]), 120)
                if s["status"] != "asking":
                    break
                time.sleep(1.5)
                if first:
                    mark("ask", "只问还没确定的几项")
                first = False
                time.sleep(3)
                n = sum(x["answer"] is not None for x in s["questions"])
                tap(page, page.locator(".m.q").nth(n).locator(".opt").first, 1.5)
                wait_for(lambda s: sum(x["answer"] is not None for x in s["questions"]) > n or s["status"] != "asking", 60, 1)
            mark("planning", "写演示故事线")
            wait_for(lambda s: s["status"] == "planned" and s.get("plan") and s["plan"].get("zh"), 240)
            mark("planned")
            time.sleep(2)
            tap(page, tab("故事线"), 1.0)
            page.evaluate("document.querySelector('.stage')?.scrollTo(0, 0)")
            mark("story", "一个主线案例，数据里预埋了几个问题")
            time.sleep(5.5)
            glide(page, 420, 3)
            mark("scenes", "演示步骤，以及要用到的示例文档")
            time.sleep(2)
            glide(page, 700, 5)
            time.sleep(2.5)

        elif ACT == "build":
            tab("故事线").click()
            time.sleep(1)
            page.evaluate("document.querySelector('.stage')?.scrollTo(0, 0)")
            time.sleep(1)
            mark("go", "确认后开始生成")
            tap(page, page.get_by_role("button", name="开始生成"), 1.0)
            mark("docs", "先写示例文档，再在 Agent Studio 建工作流")
            wait_for(lambda s: any(x["label"] == "Testing the story" for x in (s.get("build") or {}).get("stages", [])), 600, 3)
            mark("test", "用主线案例实测：AI 必须找出预埋的问题")
            wait_for(lambda s: any(x["label"] == "Building and testing" for x in (s.get("build") or {}).get("stages", [])), 600, 3)
            mark("agent", "构建智能体写应用，并在 Chrome 里逐步走查")
            wait_for(lambda s: any(x["label"] == "Final check" for x in (s.get("build") or {}).get("stages", [])), 2400, 3)
            mark("final", "最后再完整走一遍")
            s = wait_for(lambda s: s["status"] in ("ready", "stopped"), 900, 3)
            mark("ready", "演示应用生成完毕", mins=round((time.time() - marks[1]["t"]) / 60))
            time.sleep(6)

        elif ACT == "app":
            s = api(f"/sessions/{sid()}")
            n = len(s["versions"])
            time.sleep(1)
            mark("frame", "生成的演示应用，可直接操作")
            time.sleep(4)
            page.goto(f"{BASE}/d/{sid()}/{n}")
            time.sleep(2.5)
            walk = json.loads((pathlib.Path("/opt/dfbuild/work") / sid() / "walk.json").read_text())
            subs = json.loads((HERE / "app_subs.json").read_text())  # written by hand for this take: auto lines got facts wrong
            assert len(subs) == len(walk), "app_subs.json must have one entry per walk step"
            for i, st in enumerate(walk):
                x = subs[i]
                if st.get("click"):
                    loc = None
                    for cand in (page.get_by_role("button", name=st["click"]), page.get_by_role("link", name=st["click"]), page.get_by_text(st["click"], exact=False)):
                        vis = [cand.nth(j) for j in range(cand.count()) if cand.nth(j).is_visible()]
                        if vis:
                            loc = vis[0]; break
                    mark("step", x["sub"], i=i)
                    time.sleep(0.6)
                    tap(page, loc, x["hold"])
                elif st.get("waitfor"):
                    page.get_by_text(st["waitfor"], exact=False).first.wait_for(timeout=st.get("ms", 60000))
                    mark("step", x["sub"], i=i)
                    time.sleep(x["hold"])
                if x.get("then"):
                    mark("then", x["then"], i=i)
                    time.sleep(x["then_hold"])
                if x.get("until"):  # wait for a running state to finish (fast-forwarded in the edit)
                    time.sleep(1); mark("busy")
                    page.wait_for_function(f"!document.body.innerText.includes({json.dumps(x['until'])})", timeout=180000)
                    mark("done")
                    time.sleep(x["after"])
            time.sleep(2)
            mark("back")

        elif ACT == "onprem":
            time.sleep(1)
            tap(page, page.get_by_role("button", name="本地部署"), 2.5)
            mark("size", "本地部署：按这个演示的实际调用量，估算昇腾卡数")
            time.sleep(5)
            mark("figures", "VRAM、Concurrency、TTFT、TPOT，按华为实测性能推算")
            time.sleep(5.5)
            mark("change", "时延要求收紧到 TTFT ≤ 5 s，卡数随之变化")
            tap(page, page.get_by_role("radio", name=re.compile("客户")), 4.5)
            time.sleep(1)

        elif ACT == "video":
            tap(page, page.get_by_role("button", name=re.compile("视频")), 1.5)
            mark("video", "最后，一键录制带字幕的演示视频")
            tap(page, page.get_by_role("button", name=re.compile("录制")), 1.0)
            mark("recording")
            wait_for(lambda s: (s.get("video") or {}).get("state") == "recording", 30, 0.5)  # a re-take: the old video is "ready" until the click lands
            wait_for(lambda s: (s.get("video") or {}).get("state") in ("ready", "failed"), 600, 2)
            time.sleep(2.5)
            mark("play")
            page.evaluate("document.querySelector('video')?.play()")
            time.sleep(28)

        elif ACT == "studio":
            name = json.loads((APP / "server" / "sessions.json").read_text())[sid()]["workflows"]
            compare = next(w["name"] for w in name if "Compare" in w["name"])
            mark("list")
            time.sleep(5)
            tap(page, page.get_by_text(compare, exact=True).first, 1.0)
            page.get_by_text("Code Check the rules", exact=True).first.wait_for(timeout=30000)
            mark("canvas")
            time.sleep(7)
            tap(page, page.get_by_text("Code Check the rules", exact=True).first, 1.0)
            mark("code")
            time.sleep(7)

        mark("end")
        time.sleep(1)
finally:
    if rec:
        rec.terminate(); rec.wait(10)
    xvfb.terminate()
print(json.dumps(marks, ensure_ascii=False)[:2000])
