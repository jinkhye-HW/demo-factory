"""The thinking parts of Demo Factory, on the openJiuwen SDK: one Model for every step, Tavily for web search.

Steps: read the notes -> search the customer -> write the brief -> ask about gaps -> plan -> build the app -> change it.
Each step is one model call that returns JSON (or HTML for the app).
"""
import asyncio
import contextvars
import json
import logging
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

logging.disable(logging.INFO)  # hide the SDK's start-up log lines

from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig, SystemMessage, UserMessage


def _env():
    # keys live in the competition .env; values already in the environment win
    f = Path(__file__).resolve().parents[2] / ".env"
    for line in f.read_text().splitlines() if f.exists() else []:
        k, _, v = line.partition("=")
        if k and not k.startswith("#") and k not in os.environ:
            os.environ[k.strip()] = v.strip()


_env()
MODEL = os.environ.get("DF_MODEL", "deepseek-v4.1-flash-1017")
_client = ModelClientConfig(client_provider="OpenAI", api_base=os.environ["MODELARTS_BASE_URL"], api_key=os.environ["MODELARTS_API_KEY"])


def _llm(max_tokens: int, temperature: float = 0.3) -> Model:
    return Model(_client, ModelRequestConfig(model=MODEL, temperature=temperature, max_tokens=max_tokens,
                                             extra_body={"thinking": {"type": "disabled"}}))


POINTS = [  # what we must agree before building, in this order
    ("customer", "Customer unit"), ("user", "Users"), ("job", "Task"),
    ("input", "Input"), ("output", "Output"), ("wow", "Lead with"),
]


def _json(text: str):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:text.rfind("}" if text[start] == "{" else "]") + 1])


# The factory's own words (brief, ideas, questions, replies, subtitles) follow the session's language. Set per task in app.run.
LANG: contextvars.ContextVar[str] = contextvars.ContextVar("LANG", default="en")
ZH = ("\nLanguage: write every human-readable value in Simplified Chinese, the way a mainland Chinese solution architect "
      "writes a work note: natural, idiomatic business Chinese, never a word-for-word translation of English phrasing. "
      "Use the term each industry in China actually uses, not a dictionary match: bank lending says 信贷审批/信审人员/审批 "
      "(核保 and 理赔 are insurance words only), 尽职调查, 授信, 贷后; keep local document names readable (EPF 公积金报表, CTOS 征信报告). "
      "Keep people's names, company names, product names, record IDs, amounts and quotes from sources exactly as written "
      "(a person named Tan Wei Ming stays Tan Wei Ming). Acronyms stay upper case (SME, SSM, EPF, AI); 'Title Case' applies to "
      "English only. Put one half-width space between Chinese and Latin letters or digits (约 1,200 份 SME 申请). JSON keys stay English.")


def lang_rule() -> str:
    return ZH if LANG.get() == "zh" else ""


async def ask_json(system: str, user: str, max_tokens: int = 2000, local: bool = False):
    """local=True: the reply is shown to the salesperson, so it is written in the session's language."""
    for attempt in range(2):
        r = await _llm(max_tokens).invoke([SystemMessage(content=system + (lang_rule() if local else "") + "\nReply with JSON only, no prose."), UserMessage(content=user)])
        try:
            return _json(r.content)
        except (ValueError, IndexError):
            if attempt:
                raise


# ---------- web search ----------

def _tavily(query: str, n: int) -> list[dict]:
    body = json.dumps({"api_key": os.environ["TAVILY_API_KEY"], "query": query, "max_results": n, "search_depth": "basic"}).encode()
    req = urllib.request.Request("https://api.tavily.com/search", data=body, headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return [{"title": x["title"], "url": x["url"], "text": x.get("content", "")[:900]} for x in json.load(r)["results"]]


async def search(queries: list[str], n: int = 5) -> list[dict]:
    found = await asyncio.gather(*(asyncio.to_thread(_tavily, q, n) for q in queries), return_exceptions=True)
    out, seen = [], set()
    for res in found:
        for x in res if isinstance(res, list) else []:
            key = x["title"].strip().lower()
            if x["url"] not in seen and key not in seen:  # same article on two hosts counts once
                seen |= {x["url"], key}; out.append(x)
    return out[:10]


# ---------- steps ----------

async def read_notes(notes: str) -> dict:
    keys = ", ".join(f'"{k}"' for k, _ in POINTS)
    return await ask_json(
        "You help a Huawei sales engineer prepare a customer demo. Read their notes.",
        f"""Notes:\n{notes}\n
Return {{"customer": company name as people write it (short, e.g. "CIMB"), or null if no company is named,
"country": country if clear else null,
"queries": two short web searches to learn who this customer is and the business area in the notes,
"points": {{{keys}}} each a short phrase (max 8 words) taken ONLY from the notes, or null when the notes don't say.
customer = the company and unit; user = who uses the demo app day to day; job = the specific task the app does,
ONLY if the notes ask for one (a pain like "lots of manual work" or a wish for "AI" is not a task: then null);
input = what goes into the app; output = what the user gets out; wow = the result the demo opens with (what it proves first).}}""")


TONE = 'Tone: an internal working note between colleagues: factual, neutral, attributed. Never sell: no benefit claims, no "seamless", "powerful", "faster", "streamline", "empower".'


async def brief(notes: str, customer: str, results: list[dict]) -> dict:
    src = "\n\n".join(f"[{i}] {x['title']} ({x['url']})\n{x['text']}" for i, x in enumerate(results))
    return await ask_json(
        "You write the account note a salesperson reads before a meeting. Use only facts from the notes and the search "
        "results. Never invent numbers. " + TONE,
        f"""Customer: {customer}\nSales notes:\n{notes}\n\nSearch results:\n{src}\n
Return {{"name": official short name, "about": one line, max 14 words, what the company is and where,
"site": the company's own website URL from the results or null,
"facts": 2-4 facts from the search results that matter for this meeting (size, the business area in the notes, recent
  technology or AI moves), max 18 words each: [{{"text": ..., "source": result index}}],
"today": one sentence, max 22 words, what the notes say about how the work is done now, keep their numbers,
"want": one sentence, max 20 words, what they asked for, from the notes, or "" if they have no use case yet,
"musts": 0-4 hard requirements stated in the notes, max 5 words each (language, who decides, systems); [] when none;
  never pains, wishes, meeting dates, deadlines or next steps,
"sources": indexes of the results you used}}""", local=True)


async def ideas(notes: str, customer: str, about: str, results: list[dict], known: list[str] = ()) -> dict:
    """No use case yet: write ~8 candidates across the business, then a separate sceptical review picks 3 (thinking on)."""
    src = "\n".join(f"[{i}] {r['title']} ({r['url']}): {r['text']}" for i, r in enumerate(results))
    ctx = f"""Customer: {customer}: {about}\nAlready known:\n{chr(10).join('- ' + k for k in known) or '- nothing'}
Meeting notes (what was said, never proof):\n{notes}\n\nSources:\n{src or 'none'}"""
    think = Model(_client, ModelRequestConfig(model=MODEL, temperature=0.4, max_tokens=12000))
    r = await think.invoke([SystemMessage(content="""You are a senior solution architect preparing for a first meeting
with a customer who wants to explore AI. List candidate AI agent use cases for THIS customer. An agent here reads and
writes text: it can answer people from documents, check records or documents against rules, draft letters or reports,
triage and route requests, or guide a staff member step by step. Start from real work: tasks people at this customer
do by hand, many times a day or month, that their customers or staff feel. Cover different parts of the business:
at least two customer-facing, two operations or field, two back-office. Quote, never invent numbers, names or facts.
""" + TONE + lang_rule() + "\nReply with JSON only, no prose."), UserMessage(content=ctx + """\n
Return {"findings": 3-5 facts from the sources about their work, plans or problems, max 18 words: [{"text", "source": source index}],
"candidates": [8 of {
 "title": use case name in Title Case, max 6 words,
 "who": the team that would use it, max 6 words,
 "area": "customer" | "operations" | "back office",
 "problem": the work today and what is hard about it, one plain sentence max 20 words, in their terms,
 "seen": true only if a source shows this problem or workload at this customer, else false,
 "what": what the agent does about it, one plain sentence max 20 words, describing, not selling,
 "evidence": [0-2 {"quote": exact short quote (max 25 words) from a source, "source": source index}],
 "overlap": what they already run that does this, or ""}]}""")])
    got = _json(r.content) or {}
    cands = [c for c in got.get("candidates") or [] if isinstance(c, dict) and c.get("title")]
    if not cands:
        return {}
    listing = "\n".join(f"[{i}] {c.get('title')} ({c.get('area')}, {c.get('who')}): problem: {c.get('problem')} "
                         f"(seen in sources: {bool(c.get('seen'))}); agent: {c.get('what')}; overlap: {c.get('overlap') or 'none'}; "
                         f"evidence: {'; '.join(str(e.get('quote')) for e in c.get('evidence') or [] if isinstance(e, dict)) or 'none'}"
                         for i, c in enumerate(cands))
    r = await think.invoke([SystemMessage(content="""You are the sceptical reviewer. A salesperson will put three of these
in front of the customer's digital lead. Score each candidate 1-5 on: volume (how much of this work exists), agent fit
(reading, checking, drafting, answering; not prediction, dashboards or control systems they already have), buyer
interest (tied to a priority or a problem their customers or staff feel), proof (a source shows it at this customer).
Reject: anything they already run, low-volume work, AI to govern AI, ideas whose only evidence is a slogan or pillar
name. Pick the best three from different areas, best first.
""" + TONE + lang_rule() + "\nReply with JSON only, no prose."), UserMessage(content=ctx + "\n\nCandidates:\n" + listing + """\n
Return {"picks": [3 candidate indexes, best first], "set_aside": [{"i": candidate index, "why_not": max 14 words}] for every candidate not picked}""")])
    rev = _json(r.content) or {}
    picks = [i for i in rev.get("picks") or [] if isinstance(i, int) and 0 <= i < len(cands)][:3]
    picks += [i for i in range(len(cands)) if i not in picks][:3 - len(picks)]
    why = {x.get("i"): x.get("why_not", "") for x in rev.get("set_aside") or [] if isinstance(x, dict)}
    return {"findings": got.get("findings") or [], "ideas": [cands[i] for i in picks],
            "considered": [{"title": c["title"], "why_not": why.get(i) or c.get("overlap") or ""} for i, c in enumerate(cands) if i not in picks]}


async def questions(notes: str, brief_: dict, points: dict) -> list[dict]:
    open_ = [(k, label) for k, label in POINTS if not points.get(k)]
    if not open_:
        return []
    known = "\n".join(f"- {label}: {points[k]}" for k, label in POINTS if points.get(k))
    return (await ask_json(
        "You are a solution architect agreeing a demo scope with a sales colleague. Ask only what is needed, in "
        "business terms, with concrete options taken from this customer's situation. Never ask what should 'wow' or "
        "'impress'; for 'Lead with' ask which result or scenario the demo should open with. When 'Task' is open the "
        "salesperson has no idea yet: ask which use case to demo and offer the 3 most valuable AI use cases for this "
        "customer, best first, grounded in what they do and the notes.",
        f"""Customer: {brief_.get('name')} - {brief_.get('about')}\nWhat they want: {brief_.get('want')}\nNotes:\n{notes}\n
Already agreed:\n{known or '- nothing'}\n
Still open: {', '.join(f'{k} ({label})' for k, label in open_)}\n
Write one question per open item, at most 3 questions (merge the rest into your best guess).
Return {{"questions": [{{"point": key, "text": short question (max 10 words),
"options": exactly 3 {{"label": max 9 words, "hint": max 7 words why/when, "value": max 6 words to store}}}}],
"guesses": {{key: value for open items you did not ask about}}}}""", 2500, local=True))


async def plan(notes: str, brief_: dict, points: dict) -> dict:
    agreed = "\n".join(f"- {label}: {points.get(k)}" for k, label in POINTS)
    return await ask_json(
        "You design a customer demo as one story: a realistic situation, one hero record whose data hides real "
        "problems, and the app's AI finding them. Plain words.",
        f"""Customer: {brief_.get('name')} - {brief_.get('about')}\nWhat they want: {brief_.get('want')}\nNotes:\n{notes}\nAgreed:\n{agreed}\n
The demo is a small working web app for the customer's staff with realistic sample data (no real customer data).
Return {{"title": product name, 2-4 words, "for": "for <customer unit>",
"pitch": one sentence, max 20 words: what the app does and for whom, describing, not selling (no benefit claims),
"story": {{"setting": one sentence, max 22 words: who, when, what lands on their desk (a concrete moment),
  "hero": the one sample record the story follows (fictional name + id),
  "plants": 2-4 problems hidden in the hero's data that the AI must find, each max 12 words, concrete
    (what is wrong, where), each visible in the hero's documents or data; a missing-document plant may only name a
    document that is NOT in "docs" (every document in "docs" exists and is shown), "outcome": what the user does at the end, max 12 words}},
"scenes": 3 or 4 beats of that story, in order [{{"title": max 4 words, "shows": what the audience sees, max 14 words,
  "ai": key of the AI step used in this scene or null, "lead": true for the one beat the story builds to}}],
"docs": the hero's documents the demo shows, ONLY if the job is about reading paperwork, else []:
  [{{"key": snake_case, "name": the document's real-world name, "shows": what is on it, max 12 words}}] (max 3),
"data": sample records: how many, which have planted problems, max 16 words,
"language": max 6 words, "not_included": max 10 words,
"ai": 1 to 3 AI steps the app calls; each runs as a real workflow in Agent Studio, so make each a clear job on one record:
  [{{"key": snake_case id, "name": 2-4 words, "what": one line,
    "inputs": [{{"name": snake_case, "description": what the app sends, as text}}] (1-3 inputs),
    "steps": [{{"name": 1-3 words, "instruction": the system prompt for this LLM step, specific to the customer's rules}}] (1-2 steps),
    "returns": {{snake_case key: what it holds}} (2-5 keys the app shows, e.g. verdict, issues as a list, summary),
    "rules": the step's hard, checkable rules, which CODE checks (not the AI), so the verdict is exact; 0-5, [] when the
      job is judgement only. Each {{"label": the rule in plain words, max 8 words, "kind": one of max | min (a number
      vs "value") | ratio_max | ratio_min ("field" / "other" vs "value", e.g. 0.8) | days_left_min (date "field" at
      least "value" days in the future, e.g. expiry) | age_max_days (date "field" at most "value" days old) | present
      ("field" must be there) | same ("field" equals "other", e.g. the name on two documents) | one_of ("field" in
      "values" list), "field": snake_case fact, "other": snake_case fact or omit, "value": number or omit,
      "values": [..] or omit}}; the plants should break some of them,
    "facts": {{every field/other the rules use: what it is, with its unit or format}} ({{}} when no rules),
    "sample": {{input name: THE HERO RECORD's full facts as text, containing every plant}}}}]}}""", max_tokens=5000)


async def hero_card(plan_: dict) -> dict:
    """The hero record's identity, fixed once, so every document and the app use the same numbers."""
    return await ask_json("You set the exact facts of one fictional record for a demo. Consistent, realistic for the country, fictional.",
        f"""Hero: {plan_['story'].get('hero')}\nFacts: {json.dumps([a.get('sample') for a in plan_.get('ai', [])], ensure_ascii=False)}
Planted problems: {json.dumps(plan_['story'].get('plants', []), ensure_ascii=False)}
Documents: {json.dumps([d.get('name') for d in plan_.get('docs', [])], ensure_ascii=False)}\n
Return {{field label: exact value}} with 10-20 fields every document needs (names, ID and registration numbers, account
numbers, addresses, dates, amounts). The planted problems stay true (e.g. two different addresses where one is planted);
nothing else may conflict.""", 1500)


async def write_doc(customer: str, plan_: dict, doc: dict, card: dict) -> str:
    """One sample document of the hero record, as a print-ready HTML page that looks like the real thing."""
    msgs = [SystemMessage(content="""Write ONE standalone HTML page (inline CSS, no scripts, no external files) that looks like
this real-world document as it is issued in the customer's country: its layout, sections, field labels, stamps or
letterhead style, numbers and dates. A4 portrait, print-ready (@page size A4, margin 14mm). The issuer is a
fictional organisation, or the customer itself if it issues this document; never a real phone number, URL, e-mail,
address of a real office, or account number. Every name and number is fictional and
consistent with the facts given. Put a faint diagonal "SAMPLE" watermark. The facts must show the planted problems
exactly as stated, without pointing them out. Reply with the HTML only, starting with <!DOCTYPE html> and ending with </html>."""),
            UserMessage(content=f"""Customer the demo is for: {customer}
Document: {doc.get('name')} - {doc.get('shows')}
Hero record: {plan_['story'].get('hero')}
Hero fact card (use these exact values; do not invent other IDs or numbers that could conflict): {json.dumps(card, ensure_ascii=False)}
Hero facts: {json.dumps([a.get('sample') for a in plan_.get('ai', [])], ensure_ascii=False)}
Planted problems (some may be on other documents): {json.dumps(plan_['story'].get('plants', []), ensure_ascii=False)}""")]
    return await _stream(msgs, lambda n: None, 8000)


async def judge(plants: list[str], answers: str) -> list[bool]:
    """Did the AI's answers find each planted problem? One bool per plant."""
    r = await ask_json("You check an AI's output against a list of known problems. Be strict: a problem counts as found "
                       "only if the output clearly names it (same document/field and what is wrong).",
                       f"""Known problems:\n{json.dumps(plants, ensure_ascii=False)}\n\nAI output:\n{answers[:12000]}\n
Return {{"found": [true/false for each known problem, in order]}}""")
    found = r.get("found") if isinstance(r, dict) else None
    return [bool(x) for x in found][:len(plants)] if isinstance(found, list) and len(found) >= len(plants) else [False] * len(plants)


async def revise_plan(plan_: dict, request: str) -> dict:
    return await ask_json(
        "You update a demo story after the salesperson asks for a change. Keep everything else the same; keep the AI samples consistent with the hero and its plants.",
        f"""Plan:\n{json.dumps(plan_, ensure_ascii=False)}\n\nChange asked: {request}\n
Return {{"plan": the full updated plan with the same keys, in English, "reply": one short sentence saying what changed}}""" + lang_rule().replace("every human-readable value", 'the "reply"'), 3500)


APP_MUST = """Must work (the look follows the design direction):
- the customer's brand is clearly visible
- the sample records match the plan exactly: same number of records, same number with planted problems, and the
  counters/filters add up
- realistic sample records in the customer's country (local names, places, currency, ID formats), clearly fake numbers
- a small "Sample data" label in a corner
- the plan's story is walkable: the hero record is in the data with exactly the facts of the AI samples (every
  plant), and the app makes it easy to follow the scenes in order; the other records are realistic but plain
- if documents are listed below, the hero record shows them in a viewer that works like a PDF viewer: the page
  always renders at A4 width and is scaled to fit, never re-flowed narrow. Use exactly this, sized by its pane:
    <div class="docview"><iframe src="docs/<key>.html" title="<document name>"></iframe></div>
    .docview { overflow: hidden; } .docview iframe { width: 794px; border: 0; display: block; }
    // on load and on resize: const k = view.clientWidth / 794; frame.style.zoom = k;
    //                        frame.style.height = (view.clientHeight / k) + 'px';
  The page must be readable without opening the PDF: give the viewer its own pane at least 520px wide and 560px
  tall (scale 0.65 or more), never a thumbnail or a narrow side column.
  The document page brings its own grey surround and white A4 sheet: do not put a frame, card, padding, shadow or
  background around the iframe. Add a "PDF" link (href "docs/<key>.pdf", target "_blank"). When the hero's AI step
  runs, add "_docs": [their keys] to the JSON body (the server adds their text for the AI)
- if documents are listed below, the hero record (and any record) also has an "Upload document" button, so the presenter
  can bring the customer's own file (PDF, Word, text or a photo): send it as FormData field "file" to 'upload'
  (POST); the reply is {ok, key, name, pdf} (or an error {detail}); show "Reading…" meanwhile (photos can take ~20 s).
  Add it to that record's documents and open it in the same viewer (docs/<key>.html; "PDF" link only if pdf is true),
  and include its key in "_docs" on that record's next AI run. Keep uploads in memory only
- every button does exactly what its label says ("All applications" opens the list, not the previous record)
- everything clickable works: list -> detail, the AI result for each record, actions that change state, filters if useful
- the AI parts are REAL: they call the backend workflows listed below (they run in Huawei openJiuwen Agent Studio):
    const r = await fetch('api/<key>', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({<input>: text, ...})});
    const d = await r.json();  // {ok: true, result: {<returns keys>}, secs} or {ok: false, error}
  call one only when the user asks for it, show a clear working state, then render d.result well (lists as lists),
  and say quietly that it ran on Agent Studio; keep results per record so a second
  view does not call again; on ok:false or a network error show a calm message and a Retry button. Send EVERY
  fact the screen shows for that record (all fields, notes, lists) as readable text, so the AI never calls something
  missing that the user can see. The rest of the app (lists, filters, counters) works from the local sample data.
- if a workflow returns "checks" and "verdict": those rules were checked by code, so show them as such: a short list
  labelled "Checked by rule", each check as a small picture from its "draw" ({show: "bar", value, limit, side} -> a bar
  with the limit marked; {show: "dates", date, as_of, limit_days, direction} -> a short date line with the limit;
  {show: "compare", a, b} -> both values side by side, the difference highlighted; else a mark) plus the rule name and
  a pass / fail / unknown mark; use "verdict" (pass | needs_action | review) as the record's status; the AI's own words
  (issues, summary) come after, one line each
- the record list has a "Check all" action: it runs the main AI step on every record not checked yet, 2 at a time,
  each row's status updating as its result lands, then one line: N pass · N need action · N to review. Results are
  kept per record (the server also remembers them, so a repeat run is instant)
- if a logo is available, use it (<img src="logo" alt="<customer>">) where the brand appears, on a background it reads on
- no alert(); no console errors; works in a sandboxed iframe (no localStorage needed)
"""
DESIGN_BRIEF = (Path(__file__).parent / "skills" / "app-design.md").read_text()
APP_RULES = ("""Write ONE complete, working, single-file HTML app (inline CSS and JS, no external files, no CDN, no fonts to download).
It is a demo a salesperson opens in a customer meeting, so it must look like a real, polished product of the customer.
""" + APP_MUST + "Reply with the HTML only, starting with <!DOCTYPE html> and ending with </html>. No notes after it.\n\n" + DESIGN_BRIEF)


def task_md(brief_: dict, points: dict, plan_: dict, workflows: list, logo: bool, docs: list) -> str:
    """What the builder agent gets: who it is for, what was agreed, the story, the data and the backend."""
    agreed = "\n".join(f"- {label}: {points.get(k)}" for k, label in POINTS)
    p = {k: v for k, v in plan_.items() if k not in ("card",)}
    return f"""# {plan_.get('title')} for {brief_.get('name')}

{brief_.get('name')}: {brief_.get('about')}

## Agreed
{agreed}

## Story
{json.dumps({k: p.get(k) for k in ('pitch', 'story', 'scenes')}, ensure_ascii=False, indent=1)}

## Plan (data, language, AI steps with the hero's exact facts)
{json.dumps({k: v for k, v in p.items() if k not in ('pitch', 'story', 'scenes')}, ensure_ascii=False, indent=1)}

## Backend
{backend(workflows, logo, docs, plan_.get('card'))}

## Must work
{APP_MUST}"""


async def design(brief_: dict, plan_: dict, logo: bool, fonts: dict) -> str:
    """The design direction for this customer and this task, decided before any code (thinking on)."""
    r = await Model(_client, ModelRequestConfig(model=MODEL, temperature=0.7, max_tokens=12000)).invoke([
        SystemMessage(content="""You are the design lead of a top product studio, hired by this customer to design the tool
their staff will use for this exact job. You decide the direction; a developer builds it from your words alone.
Be concrete and decisive: every line is a decision someone can check in a screenshot, never an adjective list.
Avoid the generic AI-dashboard look (a row of four stat tiles over a grey table, grey-on-grey, tiny 11-12px text,
everything in cards). Choose the layout this job needs, the way a real product for this job would work."""),
        UserMessage(content=f"""Customer: {brief_.get('name')}: {brief_.get('about')} ({brief_.get('site', '')})
Logo file available: {'yes' if logo else 'no'}
Demo: {plan_.get('title')}: {plan_.get('pitch')}
Users: {plan_.get('for')}
Story: {json.dumps(plan_.get('story'), ensure_ascii=False)}
Scenes: {json.dumps(plan_.get('scenes'), ensure_ascii=False)}
Documents: {json.dumps([d.get('name') for d in plan_.get('docs') or []], ensure_ascii=False)}
Fonts available (only these): {json.dumps(fonts, ensure_ascii=False)}

Write design.md in Markdown, max 350 words. Never state data values (names, amounts, IDs, dates): the data comes from
the plan. Sections:
## Idea: one sentence: what this tool feels like and why that fits these users.
## Layout: the screen structure at 1280x800 (regions, what lives where, what the first screen shows), and how the
  presenter moves through the scenes.
## The moment: the one screen the demo builds to (the AI finding the planted problems) and exactly how it is shown
  so it lands in two seconds.
## Brand and colour: the customer's real brand colours as hex if you know them (say so if unsure), plus neutrals;
  where the brand colour is used and where it is not.
## Type: font(s) from the list and the size scale in px (body at least 14px, labels at least 12.5px).
## Details: 3-5 specific touches from this customer's world that make it feel made for them.
## Avoid: 3 things this design must not do.""")])
    return r.content.strip()


def backend(workflows: list, logo: bool, docs: list | None = None, card: dict | None = None) -> str:
    calls = "\n".join(f"- POST api/{w['key']}  inputs: {', '.join(w['inputs'])}  returns: {', '.join(w['returns'])}  ({w['what']})"
                      + (f"\n  its real reply for the hero record (d.result): {w['test_output'][:2500]}" if w.get("test_output") else "")
                      for w in workflows) or "- none: simulate the AI in JS"
    ds = "\n".join(f"- {d['key']}: {d['name']}" for d in docs or []) or "- none"
    hero = f"\nHero record fact card (use these exact values): {json.dumps(card, ensure_ascii=False)}" if card else ""
    return f"Backend workflows:\n{calls}\nDocuments of the hero record:\n{ds}{hero}\nLogo available: {'yes' if logo else 'no'}"


async def write_app(brief_: dict, points: dict, plan_: dict, workflows: list, logo: bool, docs: list, on_chars) -> str:
    agreed = "\n".join(f"- {label}: {points.get(k)}" for k, label in POINTS)
    msgs = [SystemMessage(content=APP_RULES), UserMessage(content=f"""Customer: {brief_.get('name')} - {brief_.get('about')}
Agreed:\n{agreed}\nPlan:\n{json.dumps(plan_, ensure_ascii=False, indent=1)}\n\n{backend(workflows, logo, docs, plan_.get('card'))}""")]
    return await _stream(msgs, on_chars)


async def change_app(html: str, request: str, plan_: dict, workflows: list, logo: bool, docs: list, on_chars) -> str:
    msgs = [SystemMessage(content=APP_RULES + "\nYou are changing an existing app: keep everything that works, apply the change fully."),
            UserMessage(content=f"Plan:\n{json.dumps(plan_, ensure_ascii=False)}\n{backend(workflows, logo, docs, plan_.get('card'))}\n\nChange asked: {request}\n\nCurrent app:\n{html}")]
    return await _stream(msgs, on_chars)


async def _stream(msgs, on_chars, max_tokens: int = 32000) -> str:
    out = []
    async for c in _llm(max_tokens, 0.4).stream(msgs):  # richer designs run past 16k tokens
        if c.content:
            out.append(c.content)
            on_chars(sum(map(len, out)))
    html = "".join(out).strip()
    html = re.sub(r"^```(?:html)?\s*|\s*```$", "", html)
    start = html.find("<!DOCTYPE") if "<!DOCTYPE" in html else html.find("<html")
    end = html.lower().rfind("</html>")
    return html[max(start, 0): end + 7 if end > 0 else None]  # the model sometimes adds notes after the page


def check_app(html: str) -> str | None:
    """Real check: the page is complete and every inline script parses. Returns the problem, or None."""
    if "</html>" not in html.lower():
        return "the page is cut off before </html>"
    for i, js in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", html, re.S | re.I)):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(js)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        if r.returncode:
            return f"script {i + 1} does not parse: " + (r.stderr.strip().splitlines() or ["?"])[-1]
    return None


async def fix_app(html: str, problem: str, on_chars) -> str:
    msgs = [SystemMessage(content=APP_RULES), UserMessage(content=f"This app has a problem: {problem}\nFix it and return the whole app.\n\n{html}")]
    return await _stream(msgs, on_chars)


async def suggestions(plan_: dict) -> list[str]:
    r = await ask_json("Suggest changes a salesperson might want next for this demo app.",
                       f"""Plan:\n{json.dumps(plan_, ensure_ascii=False)}\nReturn {{"items": 3 short requests, max 6 words each, imperative}}""", local=True)
    return r.get("items", [])[:3]


async def read_images(urls: list[str]) -> str:
    """An uploaded photo or scanned page (data URLs): its text, so a text-only Studio workflow can read it."""
    parts = [{"type": "text", "text": "Write out all text in these document images, in reading order, keeping labels with their values "
              "and tables as rows. Describe stamps, signatures or photos in [brackets]. Text only, no comments."}]
    r = await _llm(4000, 0).invoke([UserMessage(content=parts + [{"type": "image_url", "image_url": {"url": u}} for u in urls])])
    return r.content


async def narrate(plan_: dict, steps: list[dict], found: list[str] | None = None) -> list[str]:
    """One short subtitle per walk step, telling the demo story as a presenter would."""
    r = await ask_json("You write subtitles for a recorded product walkthrough. Each subtitle is one plain sentence a presenter "
                       "would say while that step happens, max 10 words, present tense, no jargon, no selling. A viewer with no presenter must "
                       "follow it: the first line says who is working and on what; middle lines say why the step matters; "
                       "the lines over AI results name what was found, with the key number; the last line states the outcome. "
                       "The person working is the user in \"for\"; the hero is the case or customer being worked on, never the one clicking. "
                       "Name only problems listed as found; never claim anything the steps do not show. Line i belongs to step i: "
                       "it says what THAT click or wait shows (a click on 'Request documents' is about requesting documents); the "
                       "wait for AI results may name up to two findings. Chinese lines: at most 20 characters, count them. " + TONE,
                       f"""Story:\n{json.dumps({k: plan_.get(k) for k in ('title', 'for', 'scenes')} | {"story": {k: v for k, v in (plan_.get('story') or {}).items() if k != 'plants' or found is None}}, ensure_ascii=False)}
Problems the AI really found in the test: {json.dumps(found if found is not None else (plan_.get('story') or {}).get('plants'), ensure_ascii=False)}
Steps, in order (what is clicked or waited for, with a builder note):\n{json.dumps([{k: s.get(k) for k in ('click', 'type', 'waitfor', 'note')} for s in steps], ensure_ascii=False)}
Return {{"lines": exactly {len(steps)} subtitles, one per step, following the story from the hero record to what the AI finds}}""", 1500, local=True)
    lines = [str(x).strip() for x in r.get("lines", [])]
    return lines if len(lines) == len(steps) else []


async def localize_plan(plan_: dict) -> dict | None:
    """The story stays English (the builder and Agent Studio read it); this is the Chinese copy the salesperson sees."""
    if LANG.get() != "zh":
        return None
    keep = {k: plan_.get(k) for k in ("title", "for", "pitch", "story", "scenes", "docs", "data", "language", "not_included")}
    return await ask_json("You write the Chinese edition of a demo plan for Chinese colleagues. Same meaning and structure; "
                          "rewrite each value as natural Chinese, not a literal translation. Product title: a short Chinese name (4-8 characters)." + ZH,
                          f"Plan:\n{json.dumps(keep, ensure_ascii=False)}\nReturn the same JSON with the same keys and the same list lengths. "
                          "Facts keep their meaning: \"language\" names the app's own UI language, so English stays 英文 and Bahasa Malaysia 马来文.", 3500)
