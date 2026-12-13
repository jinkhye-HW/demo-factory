"""Studio Code nodes of a demo's AI step: the plan's hard rules are checked by code, never by the model.
  check(): after the "Read the facts" LLM node. args facts (JSON text) -> checks (JSON list), verdict, summary
  merge(): after the last LLM node. args answer (JSON text), checks, verdict -> output (answer + checks; the code's
           verdict wins, so the model cannot turn a failed rule into a pass)
studio.py bakes the step's rules into RULES, so the node in Studio shows exactly what it checks.
Rule kinds (field / other name keys of the facts JSON):
  max, min (field <= / >= value)   ratio_max, ratio_min (field / other)   days_left_min (date field at least value
  days after as_of: expiry)   age_max_days (date field at most value days before as_of: recency)
  present (field not empty)   same (field equals other, ignoring case/spaces/punctuation)   one_of (field in values)
"""
import json
import re
from datetime import date

RULES = []
KINDS = ("max", "min", "ratio_max", "ratio_min", "days_left_min", "age_max_days", "present", "same", "one_of")


def _obj(v, empty):
    if isinstance(v, type(empty)):
        return v
    m = re.search(r"\{.*\}" if isinstance(empty, dict) else r"\[.*\]", str(v or ""), re.S)
    try:
        return json.loads(m.group(0)) if m else empty
    except ValueError:
        return empty


def _num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = re.sub(r"[^\d.\-]", "", str(v or "").replace(",", ""))
    try:
        return float(s)
    except ValueError:
        return None


def _day(v):
    try:
        return date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def _norm(v):
    return re.sub(r"[^a-z0-9]", "", str(v or "").lower())


def _show(v):
    return "missing" if v in (None, "") else str(v)


def rule_result(r, f, as_of):
    """(result pass | fail | unknown, evidence) for one rule on the facts."""
    res, ev = _judge(r, f, as_of)
    return res, ev, _draw(r, f, as_of)


def _draw(r, f, as_of):
    """The numbers behind a check, so the app can draw it (a bar against its limit, a date line, two names side by side)."""
    k, a, b = r.get("kind"), f.get(r.get("field")), f.get(r.get("other"))
    if k in ("max", "min"):
        return {"show": "bar", "value": _num(a), "limit": _num(r.get("value")), "side": k}
    if k in ("ratio_max", "ratio_min"):
        x, y = _num(a), _num(b)
        return {"show": "bar", "value": round(x / y, 4) if x is not None and y else None, "limit": _num(r.get("value")),
                "side": k[6:], "parts": [_show(a), _show(b)]}
    if k in ("days_left_min", "age_max_days"):
        d = _day(a)
        return {"show": "dates", "date": str(d) if d else None, "as_of": str(as_of), "limit_days": _num(r.get("value")),
                "direction": "ahead" if k == "days_left_min" else "behind"}
    if k == "same":
        return {"show": "compare", "a": _show(a), "b": _show(b)}
    return {"show": "status"}


def _judge(r, f, as_of):
    k, a, b, lim = r.get("kind"), f.get(r.get("field")), f.get(r.get("other")), r.get("value")
    if k in ("max", "min"):
        x, n = _num(a), _num(lim)
        if x is None or n is None:
            return "unknown", f"{r.get('field')} is {_show(a)}"
        return ("pass" if (x <= n if k == "max" else x >= n) else "fail"), f"{_show(a)} ({'max' if k == 'max' else 'min'} {lim})"
    if k in ("ratio_max", "ratio_min"):
        x, y, n = _num(a), _num(b), _num(lim)
        if x is None or not y or n is None:
            return "unknown", f"{r.get('field')} {_show(a)} / {r.get('other')} {_show(b)}"
        v = x / y
        return ("pass" if (v <= n if k == "ratio_max" else v >= n) else "fail"), f"{v:.2f} ({'max' if k == 'ratio_max' else 'min'} {lim})"
    if k in ("days_left_min", "age_max_days"):
        d, n = _day(a), _num(lim)
        if d is None or n is None:
            return "unknown", f"{r.get('field')} is {_show(a)}"
        days = (d - as_of).days if k == "days_left_min" else (as_of - d).days
        ok = days >= n if k == "days_left_min" else days <= n
        return ("pass" if ok else "fail"), (f"{d} ({days} days left, min {lim:g})" if k == "days_left_min"
                                            else f"{d} ({days} days old, max {lim:g})")
    if k == "present":
        return ("pass", _show(a)) if a not in (None, "", [], False) else ("fail", "missing")
    if k == "same":
        if a in (None, "") or b in (None, ""):
            return "unknown", f"{_show(a)} vs {_show(b)}"
        return ("pass" if _norm(a) == _norm(b) else "fail"), f"{a} vs {b}"
    if k == "one_of":
        allowed = [_norm(x) for x in r.get("values") or []]
        if a in (None, ""):
            return "unknown", "missing"
        return ("pass" if _norm(a) in allowed else "fail"), str(a)
    return "unknown", f"rule kind {k} not supported"


def check(args):
    f = _obj(args.get("facts"), {})
    as_of = _day(f.get("as_of")) or date.today()
    checks = []
    for r in RULES:
        res, ev, draw = rule_result(r, f, as_of)
        checks.append({"id": r.get("id"), "rule": r.get("label"), "result": res, "evidence": ev, "draw": draw})
    res = {c["result"] for c in checks}
    verdict = "needs_action" if "fail" in res else "review" if "unknown" in res else "pass"
    summary = "\n".join(f"- {c['rule']}: {c['result'].upper()} ({c['evidence']})" for c in checks)
    return {"checks": json.dumps(checks, ensure_ascii=False), "verdict": verdict, "summary": summary or "- no rules"}


def merge(args):
    out = _obj(args.get("answer"), {})
    out["checks"] = _obj(args.get("checks"), [])
    out["verdict"] = str(args.get("verdict") or "review")
    return {"output": json.dumps(out, ensure_ascii=False)}


if __name__ == "__main__":  # self-check, offline
    RULES[:] = [{"id": "R1", "label": "Loan-to-value at most 80%", "kind": "ratio_max", "field": "loan", "other": "value", "value": 0.8},
                {"id": "R2", "label": "Licence valid 90+ days", "kind": "days_left_min", "field": "licence_expiry", "value": 90},
                {"id": "R3", "label": "Name matches IC", "kind": "same", "field": "name_form", "other": "name_ic"},
                {"id": "R4", "label": "Statement within 30 days", "kind": "age_max_days", "field": "stmt_date", "value": 30},
                {"id": "R5", "label": "Income at least RM 3,000", "kind": "min", "field": "income", "value": 3000},
                {"id": "R6", "label": "Signed", "kind": "present", "field": "signature"}]
    facts = {"as_of": "2026-12-10", "loan": "RM 450,000", "value": 500000, "licence_expiry": "2027-01-15",
             "name_form": "Tan Wei Ming", "name_ic": "TAN WEI-MING", "stmt_date": "2026-11-20", "income": "RM 2,800"}
    c = check({"facts": "```json\n" + json.dumps(facts) + "\n```"})
    got = {x["id"]: x["result"] for x in json.loads(c["checks"])}
    assert got == {"R1": "fail", "R2": "fail", "R3": "pass", "R4": "pass", "R5": "fail", "R6": "fail"}, got
    assert c["verdict"] == "needs_action"
    m = json.loads(merge({"answer": '{"verdict": "pass", "summary": "ok"}', **c})["output"])
    assert m["verdict"] == "needs_action" and len(m["checks"]) == 6 and m["summary"] == "ok"
    assert check({"facts": "{}"})["verdict"] == "needs_action"  # missing signature fails, the rest unknown
    d = {x["id"]: x["draw"] for x in json.loads(c["checks"])}
    assert d["R1"]["show"] == "bar" and d["R1"]["value"] == 0.9 and d["R2"]["show"] == "dates" and d["R3"]["show"] == "compare"
    print("rules self-check ok", c["summary"], sep="\n")
