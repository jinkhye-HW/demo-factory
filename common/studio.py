"""openJiuwen Studio API helpers for the FAB setup scripts (ai_mobile_banking/, mortgage_review/).

  - call(): one REST call to the Studio manager (simple-auth user of the open-source build)
  - ensure_workspace / ensure_provider / ensure_model: personal workspace, ModelArts MaaS as an OpenAI-compatible
    provider, and the model services the FAB assets run on (idempotent)
  - api(), multipart_upload(): agent-manager calls scoped to the workspace in WS
  - ensure_models(): registers qwen3-32b (workflow LLM steps) and deepseek-v4.1-flash (agents, Skills, vision)

Settings:
  MANAGER_URL      Studio manager, default http://localhost:31111
  .env.modelarts   in the repository root (two levels above this file):
                   MODELARTS_BASE_URL, MODELARTS_API_KEY, MODELARTS_MODEL
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MANAGER = os.environ.get("MANAGER_URL", "http://localhost:31111")
PROJECT = "0"
TOKEN = os.environ.get("STUDIO_TOKEN", "")  # Studio manager login token (simple-auth user); set it in the environment
PROVIDER_NAME = "ModelArts MaaS"
WORKFLOW_MODEL = "deepseek-v4.1-flash-1017"  # qwen3-32b 404s on ModelArts since 2026-11-23
AGENT_MODEL = "deepseek-v4.1-flash-1017"  # plain name 404s on ModelArts since ~2026-12; tool calling (Skills) and image input; qwen3-32b on ModelArts has neither
MODELS = {}
WS = None
su = sys.modules[__name__]  # the scripts call helpers as bf.su.<name>


def load_env():
    env_file = ROOT / ".env.modelarts"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    missing = [k for k in ("MODELARTS_BASE_URL", "MODELARTS_API_KEY", "MODELARTS_MODEL") if not os.environ.get(k)]
    if missing:
        sys.exit(f"Missing {missing} - put them in {env_file}")
    return os.environ["MODELARTS_BASE_URL"].rstrip("/"), os.environ["MODELARTS_API_KEY"], os.environ["MODELARTS_MODEL"]


def call(method, path, body=None, params=None, raw=False, timeout=60, headers=None):
    url = f"{MANAGER}/v1/{PROJECT}/{path}"
    if params:
        url += "?" + "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items())
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json", "X-Auth-Token": TOKEN, "Cookie": f"AGENT_SID={TOKEN}",
        **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:1500]}")
    if raw:
        return text
    try:
        return json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:  # some endpoints return a bare id
        return {"id": text.strip().strip('"')}


def first_list(resp):
    """Return the first list value found in a paged response."""
    if isinstance(resp, list):
        return resp
    for v in resp.values():
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            inner = first_list(v)
            if inner:
                return inner
    return []


def ensure_workspace():
    if os.environ.get("STUDIO_WORKSPACE"):  # e.g. Demo Factory's own team workspace; default = personal space
        return os.environ["STUDIO_WORKSPACE"]
    ws = call("POST", "agent-manager/workspace/init")["workspaceList"]
    personal = next((w for w in ws if w.get("type") == "PERSON"), ws[0])
    print(f"workspace: {personal['name']} ({personal['id']})")
    return personal["id"]


def ensure_provider(ws, base_url, api_key):
    found = [p for p in first_list(call("GET", "model-manager/integration/providers", params={"workspace_id": ws}))
             if p.get("provider_name") == PROVIDER_NAME]
    if found:
        pid = found[0]["id"]
    else:
        resp = call("POST", "model-manager/integration/providers", params={"workspace_id": ws}, body={
            "provider_name": PROVIDER_NAME,
            "provider_name_en": PROVIDER_NAME,
            "description": "Huawei Cloud ModelArts MaaS (OpenAI-compatible)",
            "provider_url": base_url,
            "auth_type": "API_KEY",
            "auth_info": json.dumps({"API Key": api_key}),
        })
        pid = resp.get("id") or resp.get("provider_id")
    print(f"provider: {PROVIDER_NAME} ({pid})")
    return pid


def ensure_model(ws, provider_id, base_url, model):
    found = [m for m in first_list(call("GET", "model-manager/model-services",
                                        params={"workspace_id": ws, "provider_id": provider_id}))
             if m.get("service_name") == model]
    if found:
        mid, status = found[0]["id"], found[0].get("publish_status")
    else:
        resp = call("POST", "model-manager/model-services", params={"workspace_id": ws}, body={
            "provider_id": provider_id,
            "service_name": model,
            "model_name": model,
            "model_type": "LLM",
            "api_url": base_url + "/chat/completions",
            "interface_protocol": "openai",
            "is_support_function": True,
            "is_support_stream": True,
            "is_reasoning": True,
            "is_support_close_reasoning": True,
            "context_length": 32768,
            "throttling_policy": "100",
            "model_description": f"{model} on ModelArts MaaS",
        })
        mid, status = resp.get("id") or resp.get("model_service_id"), "offline"
    if status != "online":
        call("POST", f"model-manager/model-services/{mid}/online", params={"workspace_id": ws})
    print(f"model service: {model} ({mid})")
    return mid


def api(method, path, body=None, params=None, raw=False, timeout=120, headers=None):
    return call(method, f"agent-manager/{path}", body=body, params={"workspace_id": WS, **(params or {})},
                raw=raw, timeout=timeout, headers=headers)


def multipart_upload(path, filename, data):
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: application/zip\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{MANAGER}/v1/{PROJECT}/agent-manager/{path}?workspace_id={WS}",
                                 data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                          "X-Auth-Token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        sys.exit(f"POST {path} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:1500]}")


def ensure_models():
    base, key, _ = load_env()
    pid = ensure_provider(WS, base, key)
    ids = {m: ensure_model(WS, pid, base, m) for m in (WORKFLOW_MODEL, AGENT_MODEL)}
    MODELS.update(ids)
    MODELS["workflow_block"] = {"openai": "openai", "model_name": WORKFLOW_MODEL, "model_type": "LLM",
                                "model": ids[WORKFLOW_MODEL], "model_deployment_id": ids[WORKFLOW_MODEL]}
