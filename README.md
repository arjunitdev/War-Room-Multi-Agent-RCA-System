<h1 align="center">Sentinel</h1>

<p align="center">
  When the database, the network and the app all start alarming at once,<br/>
  Sentinel works out which one broke first, and how to fix it.
</p>

<p align="center">
  <a href="#demo-video"><b>Watch the demo</b></a>
  &nbsp;·&nbsp;
  <a href="docs/architecture.md">How it works</a>
  &nbsp;·&nbsp;
  <a href="docs/api.md">API</a>
  &nbsp;·&nbsp;
  <a href="docs/files.md">Every file</a>
</p>

<p align="center">
  <img alt="Sentinel system design: the incident responder uses the React and Vite front end, which calls the Python and FastAPI backend over REST. The backend sends the logs to the DBA, Network Engineer and Code Auditor agents, their findings go to the Judge agent, and the Judge produces the root cause analysis: root cause, evidence, timeline and recommended fix, shown in the War Room." src="https://github.com/user-attachments/assets/617b80ba-10e3-448e-b66d-ae62cac841d9" width="620"/>
</p>

<h3 align="center">Demo video</h3>

<p align="center">
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ">
    <img alt="Watch the Sentinel demo on YouTube: a full run from a simulated outage to the Judge's verdict." src="docs/images/demo-video.png" width="720"/>
  </a>
  <br/>
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ">youtube.com/watch?v=4VkltiEfwuQ</a>
</p>

## Contents

- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [One incident, start to finish](#one-incident-start-to-finish)
- [What it can't do yet](#what-it-cant-do-yet)
- [Tech stack](#tech-stack)
- [Repo layout](#repo-layout)
- [Run it locally](#run-it-locally)
- [Deploy it](#deploy-it)

## What it does

Think of a car dashboard. The engine light, the battery light and the temperature light come on together, but only one of them is the real problem. The others lit up because of it.

Websites break the same way. One small bug makes the database slow, the slow database makes the website time out, and now three teams are looking at three red screens. Sentinel finds the first domino.

Here's one outage, the "Zombie Transaction" scenario:

1. **A code bug happens first.** The app hits a `JSONDecodeError` and leaves a database connection open.
2. **The database complains 10 seconds later.** Connections are stuck asleep, holding locks.
3. **The network complains last, and loudest.** Users get `503 Service Unavailable`.
4. **Three AI experts look, each at one area.** The DBA reads only database logs, the Network Engineer only network logs, the Code Auditor only code logs. None of them sees the others' notes.
5. **An AI Judge reads their three reports** and asks which problem came first. Its answer: the code bug is the cause, the other two are side effects, and here is the fix.

<p align="center">
  <img src="docs/images/war-room.png" alt="The War Room tab during the Classic DB Deadlock scenario: three active incidents, one each under Network (API-Gateway-Timeout, warning), Database (DB-Deadlock-Critical, critical) and Code (App-Health-Check, healthy), with Refresh now and Troubleshoot buttons." width="900"/>
</p>

## How it works

The whole system is one FastAPI app with a React front end and a SQLite file.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
    <img alt="System design. The browser talks to one FastAPI server that holds the API, the chaos simulator and the alert inbox. Alerts are saved to SQLite. Troubleshoot runs the DBA, Network Engineer and Code Auditor agents at the same time; their reports go to the Judge, all four call Google Gemini, and the verdict goes back to the browser. A real monitoring tool can send alerts to the inbox too." src="docs/images/architecture-light.svg" width="900"/>
  </picture>
</p>

- **Web app**, [`web/`](web): React 19 and Vite. Three tabs. **Chaos Simulator** sets off a fake outage, **War Room** shows alerts as they land and runs the AI, **About** explains the idea.
- **Server**, [`sentinel/app.py`](sentinel/app.py): every `/api` route and the chaos simulator. It also serves the built web app, so the UI and the API share one URL.
- **Alert inbox**, [`sentinel/webhook.py`](sentinel/webhook.py): `POST /webhook/trigger` is the one way alerts get in. The simulator uses the same code, so a fake alert and a real one from a monitoring tool take the same path.
- **Agents**, [`sentinel/agents/`](sentinel/agents): three specialists and a Judge, all on Gemini 3.8 Flash through Google's `google-genai` SDK. The specialists run at the same time.
- **Incident store**, [`sentinel/incidents/store.py`](sentinel/incidents/store.py): one SQLite table of alerts, each active or cleared.

The full walkthrough, with the Judge's rules, the data model and every design decision, is in [docs/architecture.md](docs/architecture.md).

## One incident, start to finish

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant UI as Web app
    participant API as Server
    participant DB as SQLite
    participant AG as 3 specialists
    participant J as Judge

    You->>UI: Run a scenario
    UI->>API: POST /api/scenarios/execute
    loop each alert, seconds apart
        API->>DB: save alert (Database, Network or Code)
    end
    UI->>API: check for new alerts every 2 seconds
    You->>UI: Troubleshoot
    UI->>API: POST /api/troubleshoot
    API->>AG: each gets only its own logs, all at once
    AG-->>API: 3 reports
    API->>J: the 3 reports
    J-->>API: root cause and fix
    API-->>UI: verdict
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/cascade-timeline-dark.svg">
    <img alt="Timeline of the Zombie Transaction scenario. At T+0s a critical Code alert: JSONDecodeError, the thread exits without closing its DB connection; the Judge's root cause. At T+10s a Database warning: 15 connections asleep for over 10 seconds. At T+15s a critical Network alert: 503, no DB connections left. The last two are downstream symptoms." src="docs/images/cascade-timeline-light.svg" width="900"/>
  </picture>
</p>

Why each part is there:

- **Experts who can't see each other.** If the DBA could read the network logs, it would start explaining the 503s too. One area per expert gives three honest, separate opinions.
- **A separate Judge.** The experts answer "what's wrong in my area". The Judge only answers "which came first and caused the rest". Severity can't decide it: in the timeline above, the loudest alert is the last one.
- **Fixed answer shapes.** Every AI answer has to fit a Pydantic model ([`schemas.py`](sentinel/agents/schemas.py)): a status, a one-line hypothesis, quoted log lines and a confidence score. A reply that doesn't fit is retried, so the UI never shows half an answer.
- **One inbox for every alert.** Pointing a real monitoring tool at `/webhook/trigger` needs no code change.
- **Async all the way.** The three experts run side by side with `asyncio.gather`, so you wait for about one model call, not three.

## What it can't do yet

- **The logs are scripted.** Sentinel reads what it's sent; it isn't wired to a real monitoring tool yet. The inbox is where that plugs in.
- **The verdict comes from a language model.** Its rules live in the Judge's instructions, so treat the answer as a strong first opinion, not proof.
- **The hosted database is temporary.** On Vercel, SQLite lives in `/tmp` on one server instance, and a restart clears it. A shared database such as Postgres would fix that.
- **One incident at a time.** Running a scenario clears whatever was active.

## Tech stack

| Piece | Why it's here |
|---|---|
| Gemini 3.8 Flash, `google-genai` SDK | Fast, and it can answer in an exact JSON shape. Swap models with one environment variable. |
| Pydantic | One definition of each answer shape, used both to ask Gemini and to check its reply. |
| FastAPI, fully async | Runs the three experts side by side, and serves the API, the inbox and the web app from one process. |
| React 19, Vite 8 | A small single-page app that builds to static files the server can serve. |
| SQLite | One file, no setup. |
| uv | One lock file, so your machine and Vercel install the exact same Python packages. |
| Vercel | Runs the whole app as one Python function, straight from `pyproject.toml`. |

## Repo layout

```
sentinel/
├── sentinel/              the server
│   ├── app.py             API routes, chaos simulator, serves the web app
│   ├── webhook.py         alert inbox: ingest() stores one alert
│   ├── agents/            the AI side
│   │   ├── gemini.py      client, model names, the one structured-call helper
│   │   ├── specialists.py DBA, Network Engineer, Code Auditor
│   │   ├── judge.py       the Judge and its rules
│   │   └── schemas.py     AgentAnalysis and JudgeVerdict
│   └── incidents/         the data side
│       ├── store.py       SQLite
│       └── scenarios.py   the chaos scenarios
├── web/                   React app (Vite)
├── docs/                  architecture, API, a line on every file, diagrams
├── run.py                 one command to run it locally
├── pyproject.toml         Python packages and the Vercel entry point
└── AGENTS.md              rules for coding agents
```

The backend used to be split across `main.py`, `server.py` and a package called `src/`, which is also the name of the React source folder. Now it's one package, split into `agents/` and `incidents/`, so you find things by asking one question: is this about the AI, or about the alerts it reads? [docs/files.md](docs/files.md) has one line on every file.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), Node.js 22 or newer, and a free [Gemini API key](https://aistudio.google.com/app/apikey).

```bash
git clone https://github.com/arjunitdev/War-Room-Multi-Agent-RCA-System.git
cd War-Room-Multi-Agent-RCA-System

cp .env.example .env      # then put your key after GOOGLE_API_KEY=
uv sync
uv run python run.py
```

Open http://localhost:8000. In **Chaos Simulator**, pick "Zombie Transaction" and run it. Then open **War Room** and press **Troubleshoot**.

To work on the web app with hot reload, keep the server running and start Vite in a second terminal:

```bash
cd web && npm run dev     # http://localhost:3000, API calls go to :8000
```

To send your own alert, see the curl example in [docs/api.md](docs/api.md).

## Deploy it

Import the repo on Vercel and set `GOOGLE_API_KEY` in the project's environment variables. [`vercel.json`](vercel.json) installs the Python packages with uv and builds `web/`, and [`pyproject.toml`](pyproject.toml) tells Vercel where the app is.

## Author

Built by **Arjun Selvam**. [LinkedIn](https://www.linkedin.com/in/arjun-selvam/) · [Portfolio](https://arjunpage.vercel.app) · [GitHub](https://github.com/arjunitdev)
