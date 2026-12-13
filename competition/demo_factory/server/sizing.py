"""On-prem sizing from measured Ascend inference baselines.

`python sizing.py extract` reads the baseline workbooks in /root/ascend-benchmark into baseline.json.
`python sizing.py` runs the self-check.
size() = peak AI calls per second needed / measured calls per second of one setup -> setups, each answer
points at the benchmark row it came from.
"""
import json, math, re, sys
from pathlib import Path

DATA = Path(__file__).with_name("baseline.json")
SRC = Path("/root/ascend-benchmark")

# How long a person waits, per speed choice: first-token and per-token limits (ms). None = no limit.
SPEED = {"fast": (5000, 30), "normal": (15000, 60), "batch": (None, None)}
# Requests arrive in bursts: keep this share of tested capacity spare at the busiest hour (Sizing Guideline §1).
HEADROOM = {"fast": 0.3, "normal": 0.3, "batch": 0.1}

# Header text -> field. Two workbook layouts (Chinese 出口基线 and English vLLM baseline).
COLS = {
    "model": ("*模型名称", "*Model name"), "setup": ("*产品组合", "*Product portfolio"),
    "device": ("*设备信息", "*Device information"), "cards": ("*总卡数", "*Total number of car"),
    "format": ("数据格式", "Data Format"), "layout": ("组网形态", "Parallel strategy"),
    "mode": ("*场景",), "inp": ("*平均输入", "*Average input"), "out": ("*平均输出", "*Average output"),
    "conc": ("系统并发数", "System concurrency"), "ttft": ("*TTFT平均", "*TTFT average"),
    "tpot": ("*TPOT平均", "*TPOT average"), "qps": ("*QPS",),
}


def label(setup, device):
    """'A3PD分离' -> ('Atlas 800I A3', 'cluster, prefill and decode split'): the workbook's setup names in plain English."""
    gen = "A3" if "A3" in setup or "A3" in device else "A2"
    s = setup.replace(" ", "")
    how = ("cluster, prefill and decode split" if "PD" in s or re.search(r"\d\+\d|1P1D", s) else
           "single server" if "单机" in s or "standalone" in s.lower() else
           f"{m[1]} servers" if (m := re.search(r"(\d)机", s)) else
           "two servers" if "双机" in s or "two-node" in setup else setup)
    return f"Atlas 800I {gen}", how


def tokens(v):
    """'8K' -> 8192, '1M' -> 1048576, 2048 -> 2048; None for non-token inputs like '1080p'."""
    s = str(v).strip().upper()
    m = re.fullmatch(r"([\d.]+)\s*([KM]?)", s)
    if not m:
        return None
    return int(float(m[1]) * {"": 1, "K": 1024, "M": 1024 * 1024}[m[2]])


def extract():
    import openpyxl
    rows = []
    for f in sorted(SRC.glob("*.xlsx")):
        wb = openpyxl.load_workbook(f, data_only=True)
        for ws in wb.worksheets:
            data = [r for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
            hi = next((i for i, r in enumerate(data) if r[0] in ("*模型名称", "*Model name")), None)
            if hi is None:
                continue
            hdr = [str(c or "").replace("\n", " ") for c in data[hi]]
            idx = {k: next((i for i, h in enumerate(hdr) if any(h.startswith(n) for n in names)), None)
                   for k, names in COLS.items()}
            for n, r in enumerate(data[hi + 1:], start=hi + 2):
                g = {k: (r[i] if i is not None and i < len(r) else None) for k, i in idx.items()}
                try:
                    row = dict(model=str(g["model"]).strip(), setup=str(g["setup"]).strip(),
                               device=str(g["device"] or g["setup"]).strip(), cards=int(g["cards"]),
                               format=str(g["format"] or "").upper(), layout=str(g["layout"] or "").strip(),
                               mode=str(g["mode"] or "").strip(), inp=tokens(g["inp"]), out=tokens(g["out"]),
                               conc=float(g["conc"]), ttft=float(g["ttft"]), tpot=float(g["tpot"]),
                               qps=float(g["qps"]))
                except (TypeError, ValueError):
                    continue  # notes, blank cells, '/' values
                if not row["inp"] or not row["out"] or row["qps"] <= 0 or row["cards"] <= 0 or row["model"] in ("None", ""):
                    continue
                row["source"] = {"file": f.name, "sheet": ws.title, "row": n}
                rows.append(row)
    DATA.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print(len(rows), "rows ->", DATA)


def models():
    return sorted({r["model"] for r in json.loads(DATA.read_text())})


# Model size (billions of parameters) and KV cache values stored per token (all layers). From the models' public
# configs (as collected in the 算力评估 inference tool): GQA = layers x kv_heads x head_dim x 2 (K and V);
# MLA (V3/R1) = layers x (latent 512 + rope 64); V4 compressed attention = layers x 512 (approximate).
ARCH = {
    "DeepSeek-V4-Flash": (284, 43 * 512), "DeepSeek-V4-Pro": (1600, 61 * 512),
    "DS-V3.1": (671, 61 * 576), "DS-R1-0528": (671, 61 * 576),
    "Qwen3-235B": (235, 94 * 4 * 128 * 2), "Qwen3-32B": (32.8, 64 * 8 * 128 * 2),
    "Qwen3-30B": (30.5, 48 * 4 * 128 * 2), "Gemma3-12B": (12.2, 48 * 8 * 256 * 2),
}
# The NPU in each tested server, and its memory (GB).
NPU = {"A3": ("Ascend 910C", "Atlas 800I A3", 128), "A2": ("Ascend 910B", "Atlas 800I A2", 64)}
RUNTIME = 0.10  # runtime overhead on top of weights + KV cache (Sizing Guideline §1)


def gen(device):
    return "A3" if "A3" in device else "A2"


def memory(model, fmt, context, concurrency, npu_gb):
    """Minimum memory = weights + KV cache per request x concurrency + ~10% runtime -> minimum NPUs to hold it."""
    params, kv_values = ARCH[model]
    wbytes = 0.5 if "W4" in fmt else 1 if "W8" in fmt else 2
    kvbytes = 1 if "C8" in fmt else 2
    weights = params * wbytes
    kv_req = kv_values * kvbytes * context / 1e9
    kv = kv_req * concurrency
    total = (weights + kv) * (1 + RUNTIME)
    return dict(weights_gb=round(weights), kv_gb=round(kv, 1), kv_per_request_gb=round(kv_req, 2),
                runtime_gb=round(total - weights - kv, 1), total_gb=round(total), context=context,
                concurrency=concurrency, npu_gb=npu_gb, min_npus=math.ceil(total / npu_gb))


def size(model, inp, out, peak_calls_per_hour, ttft_max=None, tpot_max=None, headroom=0.3, rows=None):
    """Three steps (Sizing Guideline): memory -> speed targets -> tested capacity. Returns one answer per NPU type,
    best first, plus every tested setup. ttft_max / tpot_max in ms, None = no target."""
    rows = rows if rows is not None else json.loads(DATA.read_text())
    need = peak_calls_per_hour / 3600
    by_setup = {}
    for r in rows:
        if r["model"] == model:
            by_setup.setdefault(r["setup"], []).append(r)
    setups = []
    for setup, rs in by_setup.items():
        # smallest tested input length that covers ours; else the longest tested
        lens = sorted({r["inp"] for r in rs})
        bucket = next((x for x in lens if x >= inp), lens[-1])
        cand = [r for r in rs if r["inp"] == bucket]
        ok = [r for r in cand if (ttft_max is None or r["ttft"] <= ttft_max) and (tpot_max is None or r["tpot"] <= tpot_max)]
        # ponytail: output length scaled linearly (decode-bound); a row tested at our output length beats this
        scale = min(4.0, max(0.25, cand[0]["out"] / max(out, 1)))
        best = max(ok or cand, key=lambda r: r["qps"])
        per_setup = best["qps"] * scale
        n = max(1, math.ceil(need / (per_setup * (1 - headroom))))
        server, how = label(setup, best["device"])
        setups.append(dict(setup=setup, gen=gen(best["device"]), server=server, how=how, setups=n,
                           cards_per_setup=best["cards"], cards=n * best["cards"], fits=bool(ok), row=best,
                           measured_qps=best["qps"], adjusted_qps=round(per_setup, 4), input_bucket=bucket,
                           input_covered=bucket >= inp, used_pct=round(100 * need / (n * per_setup))))
    setups.sort(key=lambda o: (not o["fits"], o["cards"], o["gen"] != "A3"))
    answers = []
    for g in ("A3", "A2"):
        t = next((o for o in setups if o["gen"] == g), None)
        if not t:
            continue
        npu, server, gb = NPU[g]
        r = t["row"]
        secs = (r["ttft"] + r["tpot"] * out) / 1000  # one call, at the tested speed
        conc = max(1, math.ceil(peak_calls_per_hour * secs / 3600 / (1 - headroom)))  # Guideline: hour x secs / 3600, above average
        mem = memory(model, r["format"], inp + out, conc, gb) if model in ARCH else None
        cards = max(t["cards"], math.ceil((mem["min_npus"] if mem else 0) / 8) * 8)
        answers.append(dict(gen=g, npu=npu, server=server, cards=cards, servers=math.ceil(cards / 8), fits=t["fits"],
                            limit="memory" if cards > t["cards"] else "speed", memory=mem, tested=t,
                            used_pct=round(100 * need / (cards / t["cards_per_setup"] * t["adjusted_qps"]))))
    answers.sort(key=lambda a: (not a["fits"], a["cards"], a["gen"] != "A3"))
    return dict(need_qps=round(need, 4), answers=answers, setups=setups)


if __name__ == "__main__":
    if sys.argv[1:] == ["extract"]:
        extract()
        sys.exit()
    rows = json.loads(DATA.read_text())
    assert tokens("8K") == 8192 and tokens("1M") == 1048576 and tokens("1080p") is None
    # One A3 server measured at 0.5471 QPS (8K in / 1K out, high-throughput): 0.4 QPS needed, 10% spare -> 1 server
    r = size("DeepSeek-V4-Flash", 6000, 1024, 0.4 * 3600, headroom=0.1, rows=rows)
    a3 = next(o for o in r["setups"] if o["setup"] == "A3单机混部")
    assert a3["setups"] == 1 and a3["cards"] == 8 and a3["used_pct"] <= 90, a3
    a3 = next(o for o in size("DeepSeek-V4-Flash", 6000, 1024, 0.6 * 3600, headroom=0.1, rows=rows)["setups"] if o["setup"] == "A3单机混部")
    assert a3["setups"] == 2, a3
    # memory: Qwen3-32B W8A8 = 32.8 GB weights; 8K context x 0.26 MB/token ~ 2.1 GB per request
    m = memory("Qwen3-32B", "W8A8", 8192, 10, 64)
    assert m["weights_gb"] == 33 and 2.1 <= m["kv_per_request_gb"] <= 2.2 and m["min_npus"] == 1, m
    assert memory("DeepSeek-V4-Flash", "W8A8C16", 8192, 1, 128)["min_npus"] == 3
    print("ok", len(rows), "rows,", len(models()), "models:", ", ".join(models()))
    for a in size("DeepSeek-V4-Flash", 2000, 100, 1200, 15000, 60, rows=rows)["answers"]:
        print(f'  {a["cards"]} x {a["npu"]} ({a["servers"]} {a["server"]}), limit {a["limit"]}, memory min {a["memory"]["min_npus"]}, {a["used_pct"]}% busy')
