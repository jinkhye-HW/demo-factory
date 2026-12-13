# Demo Factory 演示工厂

Paste your notes from a customer meeting and get a working, branded AI demo that runs on openJiuwen.

A pre-sales engineer goes from rough meeting notes to a demo the customer can click through. Along the way Demo Factory:

1. **Researches** the customer from public web sources and writes a short brief. Every fact links to its source.
2. **Agrees** what to build. If the notes name no use case, it suggests three, each backed by the customer's public information. It asks only about the points still open (customer unit, users, task, input, output, what to show first), then writes a storyline whose sample data hides problems for the AI to find.
3. **Builds** in this order:
   - writes the sample documents
   - creates and publishes the AI steps as real **openJiuwen Agent Studio workflows**: LLM nodes read the documents, Code nodes check the hard rules, and the rules win
   - test-runs the workflows on the storyline's main record; if a planted problem is missed, it fixes the workflow once
   - has a builder agent write the app and walk it in Chrome until it works
4. **Delivers:**
   - a share link
   - a subtitled walkthrough video
   - an on-prem sizing (Ascend cards, VRAM, concurrency, TTFT, TPOT) based on the workflows' measured token use
   - changes by chat, each change saved as a new version

## Competition materials
- Slides: `competition/demo_factory/slides/demo-factory.pptx` (editable), or open `slides/index.html` in a browser.
- Walkthrough video (Chinese, about 3.5 minutes): [release v1.0](https://github.com/jinkhye-HW/demo-factory/releases/tag/v1.0).
- All demos are test scenarios, not real customer projects. Customer backgrounds come from public sources. The meeting notes, people, applicant companies, figures and documents are all made up.

## Layout
The folders mirror the server's layout, because the code finds its shared helpers by relative path.

```
common/studio.py                  Agent Studio REST helpers (workspace, model, auth)
competition/common/wf.py, env.py  workflow create / validate / publish / run; .env loader
competition/demo_factory/
  server/   FastAPI app (app.py), thinking steps on the openJiuwen SDK (brain.py),
            Studio workflows (studio.py), rule code baked into Code nodes (rules.py),
            builder agent (agent.py), sizing (sizing.py), video recorder (video.mjs)
  web/      React + Vite front end
  video/    scripts that recorded and edited the walkthrough video
  slides/   competition deck (HTML source + pptx export)
```

## Running it
It needs an openJiuwen Agent Studio, a ModelArts MaaS endpoint (DeepSeek-V4.1-Flash) and a Tavily key.

1. Put the secrets in `competition/.env`, which is never committed:
   ```
   MODELARTS_BASE_URL=...
   MODELARTS_API_KEY=...
   MODELARTS_MODEL=...
   TAVILY_API_KEY=...
   ```
2. Set these in the environment:
   - `STUDIO_TOKEN`: the Studio manager login token
   - `MANAGER_URL`: default `http://localhost:31111`
   - `STUDIO_WORKSPACE`: the team space the demos go into
3. In `competition/demo_factory`, create a Python venv at `.venv` with the openJiuwen SDK, FastAPI, uvicorn and requests, then run `npm install` in `web/`.
4. The builder agent (opencode) runs as an unprivileged user from `/opt/dfbuild`, with node and playwright-core, and only its own work folder to write in.
5. Run `./run.sh restart`. It builds the front end and serves the app and API on port 8604.

**Not included:** `server/baseline.json`, the Ascend performance baseline that the on-prem sizing reads. It comes from Huawei benchmark data that is not public. `python server/sizing.py extract` rebuilds it from the benchmark workbooks, if you have them.

`server/sessions.json` and `server/apps/` hold the five test demos shown in the slides, so the app opens with them.
