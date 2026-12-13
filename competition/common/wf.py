"""Studio helpers for the competition agents: node builders, workflow upsert/publish/run, datasource,
knowledge base, agent. Built on usecase/common/studio.py (auth, workspace, ModelArts models), same API calls as
the FAB and SHB builds.
"""
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import studio as bf  # noqa: E402

import env  # noqa: E402

BASE = f"{bf.MANAGER}/v1/{bf.PROJECT}"
H = {"X-Auth-Token": bf.TOKEN, "Cookie": f"AGENT_SID={bf.TOKEN}"}
EMBEDDING = {"type": "embedding", "name": "bge-m3", "id": "f5214afd-6dea-45e1-bff5-e6774803a1da"}
RAGFLOW_EMBEDDING = "bge-m3@jiuwen-embedding@OpenAI-API-Compatible"  # same model as the EBG datasets in RAGFlow
_READY = False
DEMO_WS = os.environ.get("DEMO_WORKSPACE")  # shared space "Customer Demos": assembled + custom demos live there
_WHERE, _DEMO_MODEL = {}, {}


def init():
    global _READY
    if not _READY:
        bf.WS = bf.ensure_workspace()
        bf.ensure_models()
        _READY = True
    return bf


def ws_of(path):
    """Workspace of the workflow / agent a path names: DEMO_WS if it lives there, else Demo Factory's own."""
    init()
    m = re.match(r"agent-manager/(workflows|agents)/([0-9a-f-]{20,})", path)
    if not DEMO_WS or not m:
        return bf.WS
    if m[2] not in _WHERE:
        r = requests.get(f"{BASE}/agent-manager/{m[1]}/{m[2]}", params={"workspace_id": DEMO_WS}, headers=H, timeout=30)
        _WHERE[m[2]] = DEMO_WS if r.status_code == 200 else bf.WS
    return _WHERE[m[2]]


def agent_model(ws):
    if ws == bf.WS:
        return bf.MODELS[bf.AGENT_MODEL]
    if ws not in _DEMO_MODEL:
        base, key, _ = bf.load_env()
        _DEMO_MODEL[ws] = bf.ensure_model(ws, bf.ensure_provider(ws, base, key), base, bf.AGENT_MODEL)
    return _DEMO_MODEL[ws]


def call(method, path, **kw):
    r = requests.request(method, f"{BASE}/{path}", params={"workspace_id": ws_of(path), **kw.pop("params", {})},
                         headers={**H, **kw.pop("headers", {})}, timeout=kw.pop("timeout", 120), **kw)
    if r.status_code >= 300:
        raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:1500]}")
    try:
        return r.json()
    except ValueError:
        return r.text


# ---------------------------------------------------------------- node builders
def field(name, typ="string", desc="", ref=None, literal=None, schema=None, required=True):
    f = {"name": name, "type": typ, "description": desc or name, "required": required, "source": "user",
         "reflection": False}
    if ref:
        f["value"] = {"type": "ref", "content": {"ref_node_id": ref[0], "ref_var_name": ref[1], "source": "user"}}
    elif literal is not None:
        f["value"] = {"type": "literal", "content": literal, "hint": desc}
    else:
        f["value"] = {"type": "generated", "content": None, "hint": "", "default": ""}
    if schema is not None:
        f["schema"] = schema
    return f


def obj_schema(cols):
    """Item schema of an array of objects: cols = [(name, type)]."""
    return {"name": "", "type": "object", "schema": [field(n, t) for n, t in cols]}


def start(template, inputs):
    """inputs = [(name, type, description)]; template = the Start node of a fresh workflow (keeps `sys`)."""
    s = json.loads(json.dumps(template))
    s["name"] = "Start"
    s["outputs"] = [o for o in s["outputs"] if o["name"] == "sys"] + [
        {"name": n, "type": t, "description": d, "required": True, "source": "user", "field_type": "input",
         "reflection": False, "value": {"type": "literal", "content": "", "hint": d}} for n, t, d in inputs]
    return s


def model_block():
    """Workflow LLM nodes run on the agent model: qwen3-32b is no longer served by ModelArts (404 Invalid model,
    checked 2026-11-23; the endpoint lists deepseek-v4.1-flash, -1017, glm-5.2, glm-5.3)."""
    mid = init().MODELS[bf.AGENT_MODEL]
    return {"openai": "openai", "model_name": bf.AGENT_MODEL, "model_type": "LLM", "model": mid,
            "model_deployment_id": mid, "model_id": mid}


def llm(nid, name, inputs, system, template, outputs=None, max_tokens=2000, json_out=False):
    outs = outputs or [field("output", "string", "text")]
    return {"id": nid, "name": name, "type": "LLM", "inputs": inputs, "outputs": outs,
            "configs": {"model": model_block(), "system_prompt": system, "template_content": template,
                        "temperature": 0.2, "top_p": 0.7, "max_tokens": max_tokens, "frequency_penalty": 0.0,
                        "history_size": 0, "enable_history": False, "stream": False, "enable_thinking": False,
                        "response_format": "json" if json_out else "text", "vision": [], "safety_barrier": False,
                        # text output (non-stream) only allows "stop the flow" on error; JSON may fall back
                        "exception_process": {"timeout": 120, "retry_times": 1, "handle_type": "defaultOutputs",
                                              "default_outputs": {o["name"]: "" for o in outs}} if json_out else
                        {"timeout": 120, "retry_times": 1, "handle_type": "interrupt"}}}


def code(nid, name, inputs, outputs, source):
    return {"id": nid, "name": name, "type": "Code", "inputs": inputs, "outputs": outputs,
            "configs": {"code": source, "exec_env": "local"}}


def sql(nid, name, ds, query, inputs, cols):
    """ds = (datasource_id, name). {{var}} in query becomes a bound parameter fed from inputs."""
    return {"id": nid, "name": name, "type": "Sql", "inputs": inputs,
            "outputs": [field("output_list", "array", "rows", schema=obj_schema(cols)),
                        field("row_num", "integer", "row count")],
            "configs": {"id": ds[0], "name": ds[1], "sql": query, "output_format": "json"}}


KB_COLS = [("document_name", "string"), ("subtitle", "string"), ("content", "string")]


def kb(nid, name, repos, query_input, top_k=5, threshold=0.3):
    """repos = [(kb_id, name, description)]."""
    return {"id": nid, "name": name, "type": "KnowledgeRepo", "inputs": [query_input],
            "outputs": [field("output_list", "array", "passages", schema=obj_schema(KB_COLS))],
            "configs": {"repos": [{"id": i, "name": n, "description": d} for i, n, d in repos], "top_k": top_k,
                        "recall_threshold": threshold, "search_mode": "doc", "faq_threshold": 0.9,
                        "need_extras_faq_search": False, "extra_params": [], "show_source": True,
                        "retrieve_image": False}}


def branch(nid, name, ref, value, op="eq"):
    return {"id": nid, "name": name, "type": "Branch", "branches": [
        {"id": "if", "configs": {"logic": "and", "conditions": [{
            "operator": op, "left": dict(field("", "string", ref=ref, required=False), refWithout=False),
            "right": dict(field("", "string", literal=value, required=False), refWithout=False)}]}},
        {"id": "default"}]}


def end(inputs, template):
    return {"id": "node_end", "name": "End", "type": "End", "inputs": inputs,
            "outputs": [{"name": "response_content", "type": "string", "description": "Final result", "required": True,
                         "source": "system", "reflection": False, "value": {"type": "generated"}}],
            "configs": {"is_stream_out": False, "response_template": template, "response_mode": "directResponse"}}


def edges(pairs):
    """pairs = [(source, target)] or (source, target, branch_id)."""
    return [{"id": str(uuid.uuid4()), "source": p[0], "target": p[1], "exception_branch": False,
             **({"branch": p[2]} if len(p) > 2 else {})} for p in pairs]


def layout(columns):
    """columns = [[node ids in column 0], [column 1], ...] -> x/y positions."""
    return {n: {"x": 60 + i * 380, "y": 120 + j * 260} for i, col in enumerate(columns) for j, n in enumerate(col)}


# ---------------------------------------------------------------- workflows
def find_workflow(name):
    r = call("GET", "agent-manager/workflows", params={"offset": 0, "limit": 200})
    rows = bf.first_list(r)
    return next((w.get("workflow_id") or w.get("id") for w in rows if w.get("name") == name), None)


def upsert_workflow(name, code_name, desc, build):
    """build(start_template) -> (nodes, edges, layouts). Creates if missing, saves, validates, publishes.
    Returns (workflow_id, version_id)."""
    wid = find_workflow(name) or call("POST", "agent-manager/workflows", json={
        "name": name, "code": code_name, "description": desc, "type": "task"})["workflow_id"]
    wf = call("GET", f"agent-manager/workflows/{wid}")
    d = wf["workflow_details"]
    tpl = next(n for n in d["nodes"] if n["type"] == "Start")
    d["nodes"], d["edges"], d["layouts"] = build(tpl)
    d["description"] = desc
    d.setdefault("configs", {})["default_model"] = {k: model_block()[k] for k in
                                                    ("model_deployment_id", "model_name", "model_type")}
    call("PUT", f"agent-manager/workflows/{wid}", json={"workflow_id": wid, "workflow_details": d, "name": name,
                                                         "description": desc})
    v = call("GET", f"agent-manager/workflows/{wid}/validate")
    if isinstance(v, dict) and not v.get("success", True):
        raise RuntimeError(f"{name} failed validation: {json.dumps(v, ensure_ascii=False)[:1500]}")
    call("POST", f"agent-manager/workflows/{wid}/versions",
         json={"version_name": time.strftime("v%Y%m%d-%H%M%S"), "version_note": name})
    vr = call("GET", f"agent-manager/workflows/{wid}/versions", params={"offset": 0, "limit": 5})
    vid = (vr.get("version_list") or bf.first_list(vr))[0]["version_id"]
    return wid, vid


def run_workflow(wid, inputs, timeout=600):
    """Trial-run (DEBUG). Returns (final_text, outputs_by_node, errors, seconds)."""
    t0 = time.time()
    hdr = {**H, "Content-Type": "application/json", "stream": "true", "X-Invoke-Mode": "DEBUG",
           "X-Language": "en", "X-Execution-Id": str(uuid.uuid4())}
    ws = ws_of(f"agent-manager/workflows/{wid}")
    r = requests.post(f"{BASE}/agent-manager/workflows/{wid}/conversations/conv-{uuid.uuid4().hex[:12]}",
                      params={"workspace_id": ws}, headers=hdr, json={"inputs": inputs}, stream=True,
                      timeout=timeout)
    r.encoding = "utf-8"
    final, outputs, errors = "", {}, []
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data:"):
            continue
        try:
            ev = json.loads(line[5:])
        except json.JSONDecodeError:
            continue
        data = ev.get("data") or {}
        if not isinstance(data, dict):
            continue
        status = data.get("status") or {}
        if ev.get("event") == "error" or (isinstance(status, dict) and status.get("code", 0) not in (0, 1)):
            errors.append({"node": data.get("node_name"), "status": status,
                           "detail": json.dumps(data, ensure_ascii=False)[:600]})
        if data.get("node_id") and data.get("outputs") is not None:
            outputs[data["node_id"]] = data["outputs"]
        if ev.get("event") == "message" and data.get("summary"):
            final = data["summary"]
    return final, outputs, errors, round(time.time() - t0, 1)


# ---------------------------------------------------------------- datasource, knowledge base
def ensure_datasource(name, database, desc):
    e = env.load()
    lst = call("GET", "agent-manager/datasource", params={"page": 1, "pageSize": 100}).get("datasources", [])
    found = next((d for d in lst if d["name"] == name), None)
    body = {"name": name, "type": "MYSQL", "desc": desc,
            "connectionInfo": {"host": e["COMP_DB_HOST_STUDIO"], "port": e["COMP_DB_PORT"], "databaseName": database,
                               "user": e["COMP_DB_USER"], "password": e["COMP_DB_PASSWORD"], "sslEnabled": False}}
    if found:
        call("PUT", f"agent-manager/datasource/{found['id']}", json=body)
        return found["id"], name
    return call("POST", "agent-manager/datasource", json=body)["id"], name


def kb_id(external_id):
    """Studio knowledge-base id of a connected RAGFlow dataset."""
    import subprocess
    assert "'" not in external_id
    out = subprocess.run(["docker", "exec", "deploy-mysql-1", "sh", "-c", 'mysql -N -uroot -p"$MYSQL_ROOT_PASSWORD" '
                          f'agent-builder -e "select id from t_knowledge_base where external_id=\'{external_id}\'"'],
                         capture_output=True, text=True).stdout.split()
    return out[0] if out else None


def ensure_kb(name, desc, files):
    """Knowledge base `name` kept in RAGFlow and connected to Studio as a third-party KB (Studio connector "Ragflow").
    RAGFlow dataset `name`: uploads files not yet in it and parses them (RAGFlow does chunking + embedding). Studio:
    adds the dataset through the existing Ragflow connection, once. Needs RAGFLOW_URL and RAGFLOW_API_KEY in ../.env
    (RAGFlow > avatar > API), for the RAGFlow tenant that Studio's Ragflow connection uses."""
    rf = env.get("RAGFLOW_URL").rstrip("/") + "/api/v1"
    rh = {"Authorization": f"Bearer {env.get('RAGFLOW_API_KEY')}"}

    def rcall(method, path, **kw):
        r = requests.request(method, f"{rf}/{path}", headers=rh, timeout=kw.pop("timeout", 120), **kw).json()
        if r.get("code") != 0:
            raise RuntimeError(f"RAGFlow {method} {path}: {r.get('message')}")
        return r.get("data")

    ds = next((d for d in rcall("GET", "datasets", params={"page_size": 100}) if d["name"] == name), None) or \
        rcall("POST", "datasets", json={"name": name, "parse_type": 1, "parser_id": "naive",  # 1 = built-in parser
                                         "embedding_model": RAGFLOW_EMBEDDING})
    did = ds["id"]

    def docs():
        return {d["name"]: d for d in rcall("GET", f"datasets/{did}/documents", params={"page_size": 100})["docs"]}

    have = docs()
    for path in map(Path, files):
        if path.name not in have:
            with open(path, "rb") as f:
                rcall("POST", f"datasets/{did}/documents", files={"file": (path.name, f, "text/markdown")}, timeout=300)
    # RAGFlow 1.0 reports parsing as progress: 0 = not started, 0-1 running, 1 = done, < 0 = failed
    todo = [d["id"] for d in docs().values() if not d.get("progress")]
    if todo:
        rcall("POST", f"datasets/{did}/chunks", json={"document_ids": todo})
    for _ in range(200):
        runs = {n: float(d.get("progress") or 0) for n, d in docs().items()}
        if all(r >= 1 or r < 0 for r in runs.values()):
            break
        time.sleep(3)
    print(f"    ragflow {name} ({did}): {runs}")
    if any(r < 1 for r in runs.values()):
        raise RuntimeError(f"RAGFlow parsing did not finish for {name}: {runs}")

    kid = kb_id(did)
    if not kid:
        init()
        v2 = f"{bf.MANAGER}/v2/{bf.PROJECT}/agent-manager"
        q = {"workspace_id": bf.WS}
        conns = requests.get(f"{v2}/third-party/knowledge-bases/connections", params={**q, "offset": 0, "limit": 50},
                             headers=H, timeout=60).json()["items"]
        cid = next((c["id"] for c in conns if c["connector_id"] == "Ragflow"), None)
        if not cid:
            raise RuntimeError("no Ragflow connection in Studio (Component Library > Knowledge Base > External "
                               "Knowledge Base Connection)")
        r = requests.post(f"{v2}/knowledge-bases/external", params=q, headers=H, timeout=60,
                          json={"knowledge_base_connection_id": cid, "knowledge_base_external_ids": [did]})
        kid = kb_id(did)
        if not kid:
            raise RuntimeError(f"Studio did not add RAGFlow dataset {name}: {r.status_code} {r.text[:600]}")
    return kid


# ---------------------------------------------------------------- agent
def upsert_agent(name, desc, instructions, prologue, questions, workflows, kbs=(), skills=(), publish=True):
    """workflows = {workflow_id: version_id}; kbs = [kb_id]; skills = [skill dict from skills list]."""
    agents = call("GET", "agent-manager/agents", params={"offset": 0, "limit": 200}).get("agent_list", [])
    aid = next((a["agent_id"] for a in agents if a["name"] == name), None) or call(
        "POST", "agent-manager/agents", json={"name": name, "description": desc, "type": "agent"})["agent_id"]
    mid = init().MODELS[bf.AGENT_MODEL]
    body = {"agent_id": aid, "name": name, "description": desc, "instructions": instructions,
            "model_deployment_id": mid, "model_name": bf.AGENT_MODEL, "service_name": bf.AGENT_MODEL,
            "model_type": "LLM",
            "model_config": {"top_p": 0.9, "temperature": 0.2, "history_size": 10, "output_format": "text",
                             "max_tokens": 8192, "frequency_penalty": 0.0, "enable_thinking": False},
            "workflows": list(workflows),
            "workflow_details": [{"workflow_id": w, "workflow_version": v} for w, v in workflows.items()],
            "skills": [{"skill_id": s["skill_id"], "skill_name": s["skill_name"], "description": s["description"],
                        "last_version_id": s.get("latest_version") or s["skill_id"]} for s in skills],
            "prologue": prologue, "suggest_queries": questions}
    if kbs:
        body["knowledge_repos"] = list(kbs)
        body["knowledge_retrieve_policy"] = {"top_k": 5, "recall_threshold": 0.3, "search_mode": "doc",
                                             "faq_threshold": 0.9, "need_extras_faq_search": False,
                                             "extra_params": []}
    call("PUT", f"agent-manager/agents/{aid}", json=body)
    if publish:
        call("POST", f"agent-manager/agents/{aid}/versions",
             json={"version_name": time.strftime("v%Y%m%d%H%M%S"), "version_note": name})
    return aid


def ask_agent(aid, query, conv=None, timeout=600):
    """One agent turn (draft, DEBUG). Returns (answer, tool_calls, seconds, conv_id)."""
    ws = ws_of(f"agent-manager/agents/{aid}")
    conv = conv or str(uuid.uuid4())
    hdr = {**H, "Content-Type": "application/json", "stream": "true", "X-Invoke-Mode": "DEBUG", "X-Language": "en"}
    t0, answer, tools, event, final = time.time(), [], [], None, None
    r = requests.post(f"{BASE}/agent-manager/agents/{aid}/conversations/{conv}", params={"workspace_id": ws},
                      headers=hdr, json={"query": query, "files": [],
                                         "model_deployment_id": agent_model(ws)},
                      stream=True, timeout=timeout)
    r.encoding = "utf-8"
    for line in r.iter_lines(decode_unicode=True):
        if not line:
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
            continue
        body = line[5:].strip() if line.startswith("data:") else line
        try:
            d = json.loads(body)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        data = d.get("data", d)
        ev = d.get("event", event)
        if ev == "plugin_start" and isinstance(d.get("plugin"), dict):
            tools.append({"tool": d["plugin"].get("name"), "args": d["plugin"].get("arguments")})
        if ev == "summary_response" and isinstance(d.get("content"), str):
            final = d["content"]
        if isinstance(data, dict):
            text = data.get("text") or data.get("content") or data.get("answer") or data.get("summary")  # controllers
            if isinstance(text, str) and ev in ("message", "answer", None, "llm_output"):
                answer.append(text)
    return final or "".join(answer), tools, round(time.time() - t0, 1), conv


# ---------------------------------------------------------------- code-node source
def code_source(*paths, entry=None):
    """entry: name of the function Studio should call as main (default: the file's own main).
    Join Python files into one Code-node script: drops `if __name__ == "__main__":` blocks and local imports
    of the other joined modules, so the node and the offline tests run the very same text."""
    import re as _re
    names = {Path(p).stem for p in paths}
    parts = []
    for p in paths:
        text = Path(p).read_text(encoding="utf-8").split('\nif __name__ == "__main__":')[0]
        text = "\n".join(l for l in text.splitlines()
                         if not _re.match(rf"\s*from ({'|'.join(names)}) import|\s*import ({'|'.join(names)})\b", l))
        parts.append(text)
    src = "\n\n".join(parts) + (f"\n\nmain = {entry}\n" if entry else "")
    for bad in ("__import__", "importlib", "subprocess", "socket", "shutil", "os.system"):
        assert bad not in src, f"Code-node blacklist word {bad!r} in {paths}"
    return src


def run_code(src, args):
    """Run a Code-node script offline exactly as Studio would: exec it, call main(args)."""
    ns = {}
    exec(compile(src, "<code-node>", "exec"), ns)
    return ns["main"](args)


# ---------------------------------------------------------------- MCP
DATA_MCP = ("Competition Data (mock)", "http://172.18.0.1:8710/mcp",
            "MOCK data of the competition agents (Partner Desk, Call-for-Fire, Demo Factory): masked real records and "
            "fictional partners/experts. Reads and writes only runtime tables.")


def live_tools(url=DATA_MCP[1]):
    """Tool names the MCP service itself serves right now (from this host)."""
    import asyncio
    from fastmcp import Client

    async def go():
        async with Client(url) as c:
            return sorted(t.name for t in await c.list_tools())
    return asyncio.run(go())


_MCP_ID = None


def ensure_mcp(name=DATA_MCP[0], url=DATA_MCP[1], desc=DATA_MCP[2]):
    """Id of the Studio MCP service `name`; registers it (custom STREAMABLE_HTTP) if missing. Studio stores the tool
    list at registration, so when the service gained tools since, the registration is replaced (workflows are
    rebuilt by the setup scripts anyway)."""
    global _MCP_ID
    if _MCP_ID:
        return _MCP_ID
    for s in call("POST", "mcp/service/list", json={}).get("mcps", []):
        if s["name"] == name:
            stored = sorted(t["name"] for t in call("GET", f"mcp/service/tools/list/{s['id']}"))
            if name != DATA_MCP[0] or stored == live_tools(url):
                _MCP_ID = s["id"]
                return _MCP_ID
            call("DELETE", f"mcp/service/delete/{s['id']}")
            print(f"  re-registering {name}: tools changed")
    import base64
    icon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" '
            'fill="#0f766e"/><text x="32" y="41" font-size="22" text-anchor="middle" fill="#fff" '
            'font-family="Arial" font-weight="bold">DB</text></svg>')
    _MCP_ID = call("POST", "mcp/deploy/1", json={
        "name": name, "name_en": name, "description": desc, "description_en": desc,
        "icon": "data:image/svg+xml;base64," + base64.b64encode(icon.encode()).decode(), "readme": "",
        "org_type": "STREAMABLE_HTTP", "auth_info": {},
        "server_config": json.dumps({"mcpServers": {url.split("//")[1].split(":")[0]: {"url": url}}}, indent=2)})
    if isinstance(_MCP_ID, dict):
        _MCP_ID = _MCP_ID.get("id") or _MCP_ID.get("data")
    return _MCP_ID


def mcp_tools(sid):
    return [t["name"] for t in call("GET", f"mcp/service/tools/list/{sid}")]


def mcp(nid, name, tool, inputs, outputs, server=DATA_MCP[0]):
    sid = ensure_mcp() if server == DATA_MCP[0] else server
    info = {"name": DATA_MCP[0], "name_en": DATA_MCP[0], "description": DATA_MCP[2]}
    return {"id": nid, "name": name, "type": "Mcp", "inputs": inputs, "outputs": outputs,
            "configs": {"id": sid, "name": DATA_MCP[0], "name_en": DATA_MCP[0], "tool_name": tool, "valid": True,
                        "original_info": info}}


# ---------------------------------------------------------------- skills
def ensure_skill(folder):
    """Import skill `folder` (SKILL.md + references/) as one package named after the folder; replaces an older copy.
    Returns the skill dict from Studio's skill list."""
    import io
    import zipfile
    folder = Path(folder)
    name = folder.name
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f"{name}/{f.relative_to(folder).as_posix()}")
    init()
    listed = bf.first_list(bf.api("GET", "skills", params={"limit": 200, "offset": 0, "published_asset": 0}))
    for s in listed:
        if s.get("skill_name") == name:
            bf.api("DELETE", f"skills/{s['skill_id']}", raw=True)
    sid = bf.multipart_upload("skills/import", f"{name}.zip", buf.getvalue())["skill_id"]
    info = bf.api("GET", f"skills/{sid}")["skill_info"]
    return {"skill_id": sid, "skill_name": name, "description": info["description"],
            "latest_version": info.get("latest_version") or sid}
