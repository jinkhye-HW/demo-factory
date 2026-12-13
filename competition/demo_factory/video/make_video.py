"""Cut record.py's acts into the submission video: demo-factory-walkthrough.mp4 (1920x1080, 30 fps, Chinese voice-over + subtitles).
Same flow as /opt/meeting-copilot/demo/edit.py: each scene = ranges of a recording (waits fast-forwarded), its narration line
(narration.py) spoken over it and shown as subtitles, a scene lasts at least as long as its line (last frame held).
Memory: this server has ~4 GB free. Every ffmpeg call cuts ONE range with input seeking (never several trims of one input, which
buffers GBs of frames), runs niced with 4 threads, and is first in line for the OOM killer (oom_score_adj 1000), not the session.
Run detached:  nohup python3 make_video.py > make_video.log 2>&1 &      (--vo makes the voice-over again)"""
import json, os, pathlib, re, subprocess, sys, wave

from narration import SCENES, VOICE, RATE

HERE = pathlib.Path(__file__).resolve().parent
REC, SEG, VO = HERE / "recording", HERE / "out" / "seg", HERE / "out" / "vo"
OUT = HERE / "demo-factory-walkthrough.mp4"
FONT = "/usr/local/share/fonts/noto-cjk/NotoSansCJKsc-Medium.otf"
BOLD = "/usr/local/share/fonts/noto-cjk/NotoSansCJKsc-Bold.otf"
LEAD = 0.4  # the narrator starts this long into a scene


def marks(act):
    m = [json.loads(l) for l in (REC / act / "marks.jsonl").read_text().splitlines()]
    t0 = m[0]["t"] - 1.5  # record.py starts ffmpeg 1.5 s before its "start" mark
    return m, t0


def M(act, kind, i=None, off=0.0):
    """seconds into recording/<act>/screen.mkv of a mark (the i-th walk step for kind="step")"""
    m, t0 = marks(act)
    return next(x["t"] - t0 for x in m if x["kind"] == kind and (i is None or x.get("i") == i)) + off


# scene -> ranges (act, from s, to s, fit): fit = play the range in that many seconds (fast-forward), None = real time
CUTS = {  # each scene trimmed to about its narration: real waits fast-forwarded, clicks and scrolling sped up a little
    "intro": "title",
    "notes": [("notes", 1.5, 10.5, 5.0)],                                                     # paste the notes, press start
    "research": [("notes", M("notes", "research", off=-6), M("notes", "ready"), 3.0), ("notes", M("notes", "brief", off=-1), M("notes", "brief", off=8), None)],
    "ideas": [("notes", M("notes", "ideas", off=-0.5), M("notes", "ideas", off=9.5), None)],
    "story": [("story", 1.5, M("story", "planning"), 10.0), ("story", M("story", "planning"), M("story", "story"), 2.0)],
    "story2": [("story", M("story", "story"), M("story", "end"), 14.0)],
    "build": [("build", 1.5, M("build", "docs", off=2), None), ("build", M("build", "docs", off=2), M("build", "ready"), 12.0),
              ("build", M("build", "ready"), M("build", "ready", off=3), None)],
    "app1": [("app", M("app", "frame"), M("app", "frame", off=2.5), None), ("app", M("app", "step", 0, -1.5), M("app", "step", 2), 9.0)],
    "app2": [("app", M("app", "step", 2), M("app", "step", 4), None)],
    "app3": [("app", M("app", "step", 4), M("app", "end"), 7.5)],
    "studio": [("studio", 1.5, M("studio", "end"), None)],
    "onprem": [("onprem", 1.5, M("onprem", "end", off=-2), None)],
    "video": [("video", 1.5, M("video", "recording", off=1.5), None), ("video", M("video", "recording", off=1.5), M("video", "play"), 2.0),
              ("video", M("video", "play"), M("video", "play", off=20), None)],  # let the generated video play
    "arch": ("still", HERE / "out" / "arch.png"),
    "outro": "title",
}
TITLE = {"intro": ("演示工厂  Demo Factory", "基于 openJiuwen Agent Studio"), "outro": ("演示工厂  Demo Factory", "从会议纪要，到可运行的演示")}
# a gentle zoom on what the narrator talks about: scene -> [(from s, to s, centre x, centre y, zoom)] in scene time, 1920x1080 frame
ZOOM = {
    "app2": [(3.0, 13.0, 1650, 470, 1.45)],   # the findings panel
    "onprem": [(6.5, 12.5, 1130, 735, 1.4)],
    "studio": [(8.0, 14.5, 960, 580, 1.3), (17.0, 23.0, 1580, 830, 1.5)],  # the canvas, then the rules code
    "video": [(9.0, 27.5, 1130, 620, 1.3)],                               # the generated video playing  # VRAM · Concurrency · TTFT · TPOT · QPS
}


def guard():
    """child process: first to be killed when memory runs out, low CPU priority"""
    pathlib.Path("/proc/self/oom_score_adj").write_text("1000")
    os.nice(10)


def run(*a):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, a)], check=True, preexec_fn=guard)


def wav_len(f):
    with wave.open(str(f)) as w:
        return w.getnframes() / w.getframerate()


def vo():
    """narration wavs with edge-tts from the Meeting Copilot venv (same voice) -> out/vo/<scene>.wav"""
    VO.mkdir(parents=True, exist_ok=True)
    script = f"""
import asyncio, json, edge_tts
async def main():
    for k, t in json.loads({json.dumps(SCENES, ensure_ascii=False)!r}):
        await edge_tts.Communicate(t, {VOICE!r}, rate={RATE!r}).save(f"{VO}/{{k}}.mp3")
asyncio.run(main())
"""
    subprocess.run(["/opt/meeting-copilot/.venv/bin/python", "-c", script], check=True)
    for k, _ in SCENES:
        run("-i", VO / f"{k}.mp3", "-ar", 48000, "-ac", 2, VO / f"{k}.wav")


def chunks(text, n=26):
    """subtitle pieces shown one at a time, cut after punctuation; each gets time in proportion to its length"""
    out, cur = [], ""
    for part in [p for p in re.split(r"(?<=[，。：；？！、])", text) if p]:
        if cur and len(cur) + len(part) > n:
            out.append(cur); cur = ""
        cur += part
    return out + ([cur] if cur else [])


def zoompan(k):
    zs = ZOOM.get(k)
    if not zs:
        return "null"
    ease = lambda a, b: f"(st(1,clip(min((it-{a})/0.6,({b}-it)/0.6),0,1))*ld(1)*(3-2*ld(1)))"  # noqa: E731
    z = "1" + "".join(f"+{z - 1}*{ease(a, b)}" for a, b, _, _, z in zs)
    pick = lambda i: "+".join(f"between(it,{a},{b})*{(x, y)[i]}" for a, b, x, y, _ in zs) + \
        f"+(1-({'+'.join(f'between(it,{a},{b})' for a, b, *_ in zs)}))*{(960, 540)[i]}"  # noqa: E731
    return (f"zoompan=z='{z}':x='clip(({pick(0)})-iw/zoom/2,0,iw-iw/zoom)':y='clip(({pick(1)})-ih/zoom/2,0,ih-ih/zoom)'"
            f":d=1:s=1920x1080:fps=30")


def scene(k, text):
    """one scene -> out/seg/<k>.mp4"""
    v = wav_len(VO / f"{k}.wav")
    need = LEAD + v + 1.0
    parts, total = [], 0.0
    if isinstance(CUTS[k], tuple):  # a still picture (the architecture card)
        d = LEAD + v + 2.0
        f = SEG / f"{k}-0.mp4"
        run("-loop", 1, "-t", d, "-i", CUTS[k][1], "-vf", f"fade=in:0:12,fade=out:st={d - 0.5}:d=0.5,fps=30,format=yuv420p",
            "-threads", 4, "-c:v", "libx264", "-crf", 18, "-an", f)
        parts.append(f); total = d
    elif CUTS[k] == "title":
        t1, t2 = TITLE[k]
        d = LEAD + v + 1.6
        run("-ss", 4, "-i", REC / "notes" / "screen.mkv", "-frames:v", 1, SEG / "bg.png")  # the factory home page
        f = SEG / f"{k}-0.mp4"
        run("-loop", 1, "-t", d, "-i", SEG / "bg.png", "-vf",
            f"boxblur=20:2,eq=brightness=-0.34,drawtext=fontfile={BOLD}:text='{t1}':fontsize=80:fontcolor=white:x=(w-tw)/2:y=h/2-100,"
            f"drawtext=fontfile={FONT}:text='{t2}':fontsize=40:fontcolor=0xC8CAD2:x=(w-tw)/2:y=h/2+16,"
            f"fade=in:0:15,fade=out:st={d - 0.5}:d=0.5,fps=30,format=yuv420p", "-threads", 4, "-c:v", "libx264", "-crf", 18, "-an", f)
        parts.append(f); total = d
    else:
        for i, (act, a, b, fit) in enumerate(CUTS[k]):
            last = i == len(CUTS[k]) - 1
            speed = (b - a) / fit if fit else 1.0
            d = (b - a) / speed
            hold = max(0.0, need - total - d) if last else 0.0  # past the range's end the last frame is held
            f = SEG / f"{k}-{i}.mp4"
            run("-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", REC / act / "screen.mkv", "-vf",
                f"setpts=(PTS-STARTPTS)/{speed:.4f},fps=30,tpad=stop_mode=clone:stop_duration={hold:.2f},format=yuv420p",
                "-threads", 4, "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-an", f)
            parts.append(f); total += d + hold
    subs, t, pieces = [], LEAD, chunks(text)
    for j, c in enumerate(pieces):
        tf = SEG / f"{k}-sub{j}.txt"; tf.write_text(c.rstrip("，、。"), encoding="utf-8")
        d = v * len(c) / len(text)
        subs.append(f"drawtext=fontfile={FONT}:textfile={tf}:expansion=none:fontsize=40:fontcolor=white:box=1:boxcolor=black@0.66:boxborderw=16"
                    f":x=(w-tw)/2:y=h-th-40:enable='between(t,{t:.2f},{t + d + (0.3 if j == len(pieces) - 1 else 0):.2f})'")
        t += d
    vin = sum([["-i", p] for p in parts], [])
    vf = "".join(f"[{i}:v]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[c];[c]{zoompan(k)},{','.join(subs)}[v]"
    af = f"[{len(parts)}:a]adelay={int(LEAD * 1000)}:all=1,apad[a]"
    run(*vin, "-i", VO / f"{k}.wav", "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[a]", "-threads", 4,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", 48000,
        "-t", f"{total:.3f}", SEG / f"{k}.mp4")
    return total


def main():
    SEG.mkdir(parents=True, exist_ok=True)
    if "--vo" in sys.argv or not all((VO / f"{k}.wav").exists() for k, _ in SCENES):
        vo()
    total = 0.0
    only = [a for a in sys.argv[1:] if not a.startswith("--")]  # e.g. `make_video.py app2` re-renders one scene, then joins
    for k, text in SCENES:
        if not only or k in only or not (SEG / f"{k}.mp4").exists():
            scene(k, text)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(SEG / f"{k}.mp4")],
                                 capture_output=True, text=True).stdout)
        total += d; print(f"{k:10} {d:5.1f} s", flush=True)
    (SEG / "list.txt").write_text("".join(f"file '{SEG / k}.mp4'\n" for k, _ in SCENES))
    run("-f", "concat", "-safe", 0, "-i", SEG / "list.txt", "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:a", "aac", "-b:a", "192k", "-ar", 48000, "-movflags", "+faststart", OUT)
    print(f"{OUT}  {total:.0f} s", flush=True)


if __name__ == "__main__":
    main()
