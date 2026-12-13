"""Agent Studio side of a demo: the AI steps the plan names become real Studio workflows in the shared space
"Customer Demos", built with the competition's proven helpers (competition/common/wf.py: create, validate, publish, run).

A workflow here = Start (the step's named text inputs) -> 1-3 LLM nodes in a row -> End. The last LLM node answers
in JSON with the keys the plan lists, so the demo app can show the result. Blocking calls: run them in a thread.
A step with hard rules (amounts, ratios, dates, matching fields) gets them checked by code, not by the model:
Start -> LLM "Read the facts" -> Code "Check the rules" (rules.py, rules baked in) -> LLM steps (told the results)
-> Code "Merge" (the code's verdict and checks win) -> End.
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("STUDIO_WORKSPACE", "2662d7faba57465c9df97480f4825715")  # team space "Customer Demos"
os.environ.pop("DEMO_WORKSPACE", None)  # everything of this tool lives in that one space
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import wf  # noqa: E402
from wf import start, llm, code, end, edges, layout, field  # noqa: E402
try:  # as server.studio inside the app; plain module when run as the self-check script
    from . import rules
except ImportError:
    import rules  # noqa: E402

RULES_SRC = Path(rules.__file__)

SPACE = "Customer Demos"


def _name(*parts) -> str:
    s = re.sub(r"[^A-Za-z0-9_\-() ]", " ", " - ".join(p for p in parts if p))  # Studio's allowed characters
    return re.sub(r" +", " ", s).strip()[:64].strip(" -")


def _var(s: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_") or "input")[:30]


def step_rules(spec: dict) -> list[dict]:
    """The step's usable hard rules (known kind, fields named), max 6."""
    ok = []
    for r in spec.get("rules") or []:
        if isinstance(r, dict) and r.get("kind") in rules.KINDS and r.get("field") and r.get("label") \
                and (r["kind"] not in ("same", "ratio_max", "ratio_min") or r.get("other")):
            ok.append({**r, "id": r.get("id") or f"R{len(ok) + 1}", "field": _var(r["field"]),
                       **({"other": _var(r["other"])} if r.get("other") else {})})
    return ok[:6]


def _rules_code(rs: list[dict], entry: str) -> str:
    src = wf.code_source(RULES_SRC, entry=entry)
    return src.replace("RULES = []", f"RULES = json.loads({json.dumps(json.dumps(rs, ensure_ascii=False))})", 1)


def _graph(spec: dict):
    inputs = [(_var(i["name"]), i.get("description", "")[:200]) for i in spec["inputs"][:4]]
    steps = spec["steps"][:3]
    keys = ", ".join(f'"{k}": {v}' for k, v in spec["returns"].items())
    rs = step_rules(spec)
    facts = {f: "" for r in rs for f in (r["field"], r.get("other")) if f} | {_var(k): v for k, v in (spec.get("facts") or {}).items()}

    def build(tpl):
        nodes = [start(tpl, [(n, "string", d) for n, d in inputs])]
        given = "\n".join(f"{n}:\n{{{{{n}}}}}" for n, _ in inputs)
        refs0 = [field(n, "string", ref=("node_start", n)) for n, _ in inputs]
        if rs:
            want = ", ".join(f'"{k}": {d or k}' for k, d in facts.items())
            nodes.append(llm("node_facts", "LLM Read the facts", refs0,
                             "Read the record and its documents and copy out these facts. Do not judge anything.\n"
                             f"Answer ONLY with a JSON object with these keys: {{{want}, \"as_of\": the record's own date "
                             "(today in the story) or null}}. Numbers as plain numbers (no currency, no commas), "
                             "dates as YYYY-MM-DD, null when the record does not state it.", given + "\n\nReply with the JSON object only.",
                             max_tokens=800))
            nodes.append(code("node_rules", "Code Check the rules", [field("facts", "string", ref=("node_facts", "output"))],
                              [field("checks", "string"), field("verdict", "string"), field("summary", "string")],
                              _rules_code(rs, "check")))
        prev = [field("rule_results", "string", ref=("node_rules", "summary"))] if rs else []
        for i, st in enumerate(steps):
            last = i == len(steps) - 1
            nid = f"node_step{i + 1}"
            refs = refs0 + prev
            tmpl = given + "".join(
                f"\n\n{'Rule results (checked by code, final)' if r['name'] == 'rule_results' else 'Result of the previous step'}:\n{{{{{r['name']}}}}}"
                for r in prev)
            system = st["instruction"] + (f"\nAnswer ONLY with a JSON object with these keys: {{{keys}}}." if last else
                                          "\nWrite a short, plain result for the next step.")
            if rs:
                system += ("\nThe rule results were checked by code and are final: explain them, never contradict them, "
                           "and add only problems the rules do not cover.")
            if last:  # Studio's JSON mode maps keys onto node outputs and drops the rest: ask for JSON text instead
                tmpl += "\n\nReply with the JSON object only, no other text."
            nodes.append(llm(nid, f"LLM {st['name']}"[:40], refs, system, tmpl, max_tokens=1500))
            prev = ([field("rule_results", "string", ref=("node_rules", "summary"))] if rs else []) + \
                [field(f"step{i + 1}", "string", ref=(nid, "output"))]
        out = f"node_step{len(steps)}"
        if rs:
            nodes.append(code("node_merge", "Code Merge (rules win)",
                              [field("answer", "string", ref=(out, "output")), field("checks", "string", ref=("node_rules", "checks")),
                               field("verdict", "string", ref=("node_rules", "verdict"))],
                              [field("output", "string")], _rules_code(rs, "merge")))
            out = "node_merge"
        nodes.append(end([field("output", "string", ref=(out, "output"))], "{{output}}"))
        ids = [n["id"] for n in nodes]  # built in flow order
        return nodes, edges(list(zip(ids, ids[1:]))), layout([[i] for i in ids])
    return build, [n for n, _ in inputs]


def parse(text: str):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m[0]) if m else None
    except ValueError:
        return None


def create(sid: str, customer: str, title: str, spec: dict, docs_text: str = "") -> dict:
    """Create (or update) + publish + test-run one workflow on the story's hero record (plus its documents' text).
    Returns what the session keeps about it, including the test answer for the story check."""
    build, inputs = _graph(spec)
    name = _name(customer, title, spec["name"])
    wid, vid = wf.upsert_workflow(name, f"df2_{sid}_{_var(spec['key'])}"[:60], spec.get("what", "")[:300], build)
    test = test_values(spec, inputs, docs_text)
    final, outs, errs, secs = wf.run_workflow(wid, test, timeout=180)
    return {"key": spec["key"], "name": name, "what": spec.get("what", ""), "id": wid, "version": vid,
            "inputs": inputs, "returns": list(dict.fromkeys(list(spec["returns"]) + (["verdict", "checks"] if step_rules(spec) else []))),
            "rules": [r["label"] for r in step_rules(spec)], "ok": not errs and parse(final) is not None,
            "secs": secs, "space": SPACE, "test_output": final[:6000], "usage": usage(outs)}


def test_values(spec: dict, inputs: list[str], docs_text: str = "") -> dict:
    """The story's hero record (plus its documents' text): what the build test-runs, and what sizing measures."""
    sample = {k: str(v) for k, v in (spec.get("sample") or {}).items()}
    test = {n: sample.get(n, "") for n in inputs}
    if docs_text and inputs:
        test[inputs[0]] = (test[inputs[0]] + "\n\n" + docs_text).strip()
    return test


def usage(outputs: dict) -> list[dict]:
    """Tokens of each model call in one run, as Agent Studio reports them on its LLM nodes."""
    return [{"node": nid, "in": o["input_tokens"], "out": o["output_tokens"]} for nid, o in outputs.items()
            if isinstance(o, dict) and o.get("input_tokens")]


def run(w: dict, values: dict) -> dict:
    final, outs, errs, secs = wf.run_workflow(w["id"], {n: str(values.get(n, ""))[:6000] for n in w["inputs"]}, timeout=180)
    if errs:
        return {"ok": False, "error": "The workflow stopped", "secs": secs}
    return {"ok": True, "result": parse(final), "text": final, "secs": secs, "usage": usage(outs)}


def delete(kind: str, oid: str) -> bool:
    """Delete one Studio object (kind workflows | agents); True also when it is already gone."""
    try:
        wf.call("DELETE", f"agent-manager/{kind}/{oid}")
    except Exception as e:
        if not any(x in str(e).lower() for x in ("404", "not exist", "not found")):
            raise
    return True


if __name__ == "__main__":  # self-check: one rule-checked workflow end to end in Customer Demos
    spec = {"key": "precheck", "name": "Self check", "what": "Pre-checks a loan", "inputs": [{"name": "record", "description": "The application"}],
            "steps": [{"name": "Review", "instruction": "You pre-check SME loan applications for a bank officer."}],
            "returns": {"verdict": "pass or needs_action", "issues": "list of problems", "summary": "one line"},
            "facts": {"loan": "loan amount", "value": "collateral value", "licence_expiry": "business licence expiry date"},
            "rules": [{"label": "Loan-to-value at most 80%", "kind": "ratio_max", "field": "loan", "other": "value", "value": 0.8},
                      {"label": "Licence valid 90+ days", "kind": "days_left_min", "field": "licence_expiry", "value": 90}],
            "sample": {"record": "Date 2026-12-10. Seri Murni Furniture Sdn Bhd asks RM 450,000 against a factory valued "
                                 "RM 500,000. Business licence expires 2027-01-15. Bank statements Jun-Nov 2026 attached."}}
    w = create("selftest", "Demo Factory", "Self check", spec)
    print({k: w[k] for k in ("name", "ok", "returns", "rules", "secs")})
    r = parse(w["test_output"])
    print(json.dumps(r, indent=1, ensure_ascii=False))
    assert w["ok"] and r["verdict"] == "needs_action" and [c["result"] for c in r["checks"]] == ["fail", "fail"], r
    print("studio self-check ok")
