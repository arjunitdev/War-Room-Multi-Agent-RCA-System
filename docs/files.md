# Every file, in one line

A map of the whole repo, so you can find the right file without opening ten. If you add a file, add its line here.

## Root

| File | What it's for |
|---|---|
| `README.md` | Start here. |
| `AGENTS.md` | Commands and rules for coding agents working in this repo. |
| `run.py` | One command to run Sentinel locally: builds the React app if needed, then starts the server on port 8000. |
| `pyproject.toml` | Python dependencies, and `tool.vercel.entrypoint`, which tells Vercel where the app is. |
| `uv.lock` | Exact versions of every Python package, so every install matches. Updated by `uv lock`. |
| `vercel.json` | Vercel settings: it's a FastAPI app, install with uv, build `web/` first. |
| `.env.example` | Every setting the server reads, with no values. Copy it to `.env`. |
| `.gitignore` | Keeps secrets, the database, build output and virtual environments out of git. |
| `.vercelignore` | Files Vercel never uploads: `.env`, the local database, `node_modules`, `docs/`. |

## `sentinel/`: the server

| File | What it's for |
|---|---|
| `app.py` | The FastAPI app. Every `/api` route, the chaos simulator (`fire_alerts()`), the troubleshoot flow, and serving the built React app. |
| `webhook.py` | The alert inbox. `POST /webhook/trigger` and the `ingest()` function that stores one alert. |
| `__init__.py` | Marks `sentinel` as a package. |

## `sentinel/agents/`: the AI side

| File | What it's for |
|---|---|
| `gemini.py` | The Gemini client, the model names, and `generate_structured()`, the one helper every agent call goes through. |
| `specialists.py` | `SpecialistAgent` plus the three role prompts: DBA, Network Engineer, Code Auditor. |
| `judge.py` | `JudgeAgent` and its instructions: the causal hierarchy and the T+0s rule. |
| `schemas.py` | `AgentAnalysis` and `JudgeVerdict`, the two shapes every answer must fit. |
| `__init__.py` | Marks the folder as a package. |

## `sentinel/incidents/`: the data side

| File | What it's for |
|---|---|
| `store.py` | SQLite reads and writes for the `incidents` table. Picks `state/` locally and `/tmp` on Vercel. |
| `scenarios.py` | The three chaos scenarios. Add a new one here and the UI lists it. |
| `__init__.py` | Marks the folder as a package. |

## `web/`: the React app

| File | What it's for |
|---|---|
| `src/App.tsx` | Header and the three tabs. |
| `src/main.tsx` | Mounts `App` into the page. |
| `src/components/AboutSection.tsx` | The About tab. Static text, no API calls. |
| `src/components/ChaosSimulator.tsx` | Lists scenarios from `/api/scenarios` and fires one. |
| `src/components/WarRoom.tsx` | Polls incidents every 2 seconds, runs `/api/troubleshoot`, shows each agent's report and the verdict. |
| `src/index.css` | Precompiled Tailwind CSS. Classes not already in it won't work until it's rebuilt. |
| `src/assets/workflow-illustration.png` | The picture on the About tab. |
| `index.html` | Page shell that Vite builds from. |
| `vite.config.ts` | Builds to `build/`. The dev server on port 3000 forwards `/api` and `/webhook` to port 8000. |
| `package.json`, `package-lock.json` | npm packages (React, React DOM, lucide icons, Vite) and their exact versions. |

## `docs/`

| File | What it's for |
|---|---|
| `architecture.md` | How Sentinel works, with every diagram and the reasons behind each choice. |
| `api.md` | Every endpoint, with a curl example. |
| `files.md` | This page. |
| `images/make_diagrams.py` | Draws the architecture and timeline SVGs. Run it after editing the diagram text. |
| `images/*.svg` | The diagrams, each in a light and a dark version. |
| `images/war-room.png` | Screenshot of the War Room during a scenario. |
| `images/demo-video.png` | Cover picture for the demo video link in the README. |
