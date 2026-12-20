<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
    <img alt="Sentinel: three AI specialists look at an outage from their own corner, and a fourth, the Judge, works out which alert started it." src="docs/images/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <b>Multi-agent root cause analysis for cascading failures.</b><br>
  When the database, the network and the app all start alerting at once, Sentinel tells you which one actually started it.
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ"><img alt="Watch the demo on YouTube" src="https://img.shields.io/badge/demo-watch%20on%20YouTube-FF0000?logo=youtube&logoColor=white"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React 18" src="https://img.shields.io/badge/React%2018-20232A?logo=react&logoColor=61DAFB">
  <img alt="Google Gemini" src="https://img.shields.io/badge/Google%20Gemini-8E75B2?logo=googlegemini&logoColor=white">
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ">Demo video</a> ·
  <a href="#system-design">System design</a> ·
  <a href="#run-it-locally">Run it locally</a> ·
  <a href="https://sentinel-five-pi.vercel.app">Live site</a>
</p>

<p align="center">
  <img alt="Sentinel's About tab: the headline 'Autonomous Root Cause Analysis. Separating Signal from Noise.' above two cards, 'The Current Reality' and 'The Sentinel Approach', with About, Chaos Simulator and War Room tabs at the top." src="docs/images/about-page.png" width="90%">
</p>

---

## Contents

- [The problem](#the-problem)
- [How you use it](#how-you-use-it)
- [System design](#system-design)
  - [The big picture](#the-big-picture)
  - [The parts](#the-parts)
  - [One full run, step by step](#one-full-run-step-by-step)
  - [Why the first alert matters](#why-the-first-alert-matters)
  - [How the Judge decides](#how-the-judge-decides)
  - [What the agents must return](#what-the-agents-must-return)
  - [Data model](#data-model)
  - [Where it runs](#where-it-runs)
  - [Design decisions](#design-decisions)
- [The built-in scenarios](#the-built-in-scenarios)
- [Tech stack](#tech-stack)
- [Repo layout](#repo-layout)
- [Run it locally](#run-it-locally)
- [API](#api)
- [Limits](#limits)

## The problem

One bad query locks a table. A few seconds later the connection pool runs dry, and the load balancer starts returning 503s. Now three dashboards are red at the same time, and the loudest alert is the one furthest from the cause.

In a real incident, people pick a layer and defend it. The network engineer sees timeouts, the DBA sees locks, and an hour goes by before someone finds the one exception that started it.

Sentinel copies how a good incident review works. Each layer gets its own specialist who sees only that layer's logs. Then a Judge reads the specialists' reports, puts the events in time order, and names the first failure as the root cause.

## How you use it

The app has three tabs. Watch the [demo video](https://www.youtube.com/watch?v=4VkltiEfwuQ) to see a full run.

1. **Chaos Simulator.** Pick a scenario, such as "Zombie Transaction", and run it. Sentinel fires three alerts, one per layer, a few seconds apart, the same way a real outage spreads ([`ChaosSimulator.tsx`](web/src/components/ChaosSimulator.tsx)).
2. **War Room.** Incidents show up under Network, Database and Code as they land. The page checks for new ones every 2 seconds ([`WarRoom.tsx`](web/src/components/WarRoom.tsx)).
3. **Troubleshoot.** Press it, and the specialists read their logs in parallel. Each one returns a status, a one-line hypothesis, the log lines it relied on, and a confidence score.
4. **Verdict.** The Judge reads the three reports and returns the root cause, the chain from trigger to symptom, and a concrete fix.

## System design

### The big picture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="Architecture diagram. The browser fires a scenario at the main server on port 8000 (1). The main server posts each alert to the alert receiver on port 8001 (2), which saves it to SQLite (3). The browser polls the main server, which reads active incidents (4). Troubleshoot runs the DBA, Network Engineer and Code Auditor agents in parallel (5); their reports go to the Judge, all four call Google Gemini, and the verdict goes back to the browser (6)." src="docs/images/architecture-light.svg" width="100%">
</picture>

There are two small FastAPI servers on purpose. The **main server** is what you talk to. The **alert receiver** stands in for whatever pages you in production, such as a monitoring tool's webhook. The chaos simulator sends its alerts to the receiver over HTTP instead of writing to the database directly, so alerts enter Sentinel the same way real ones would.

The numbers in the picture match these steps:

1. You start a scenario in the browser.
2. The main server sends each alert to the receiver, waiting the scenario's delay between them.
3. The receiver tags the alert Database, Network or Code from its `source` field and saves it.
4. The War Room polls for active incidents every 2 seconds.
5. Troubleshoot starts one specialist per layer that has incidents, in parallel threads.
6. The Judge turns the reports into one verdict, which goes back to the browser.

### The parts

- **React app** in [`web/`](web/). Three tabs, no state library, plain `fetch` calls to `/api`. The main server serves the built files from `web/build`.
- **Main server** in [`sentinel/app.py`](sentinel/app.py). Holds every `/api` route: list and fire scenarios, read and clear incidents, and run the analysis. It runs the specialists in a `ThreadPoolExecutor`, so three model calls take about as long as one.
- **Alert receiver** in [`sentinel/webhook.py`](sentinel/webhook.py). Takes `POST /webhook/trigger`, works out the layer, and stores the incident. It is the only thing that writes new incidents.
- **Incident store** in [`sentinel/incidents/store.py`](sentinel/incidents/store.py). One SQLite table. Clearing an incident sets its status to `cleared` instead of deleting the row.
- **Scenarios** in [`sentinel/incidents/scenarios.py`](sentinel/incidents/scenarios.py). Each one is three alerts with log text and a delay. The UI lists whatever is in this file.
- **Specialists** in [`sentinel/agents/specialists.py`](sentinel/agents/specialists.py). One `SpecialistAgent` class and three role prompts: DBA, Network Engineer and Code Auditor.
- **Judge** in [`sentinel/agents/judge.py`](sentinel/agents/judge.py). Never sees raw logs, only the specialists' reports.
- **Answer shapes** in [`sentinel/agents/schemas.py`](sentinel/agents/schemas.py). Pydantic models that every model reply must fit. [`gemini_schema.py`](sentinel/agents/gemini_schema.py) strips the schema keywords Gemini won't accept, and Pydantic checks them again when the reply comes back.
- **Vercel entry point** in [`api/index.py`](api/index.py). Wraps the FastAPI app with Mangum so it can run as a serverless function.

### One full run, step by step

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant UI as React app
    participant App as Main server :8000
    participant RX as Alert receiver :8001
    participant DB as SQLite
    participant AG as Specialists x3
    participant J as Judge
    participant G as Gemini

    You->>UI: Run "Zombie Transaction"
    UI->>App: POST /api/scenarios/execute
    App->>DB: mark old incidents cleared
    App-->>UI: started, 3 payloads
    loop each alert, after its delay
        App->>RX: POST /webhook/trigger
        RX->>DB: INSERT incident (category from source)
    end
    loop every 2 seconds
        UI->>App: GET /api/incidents/status
        App->>DB: SELECT active incidents
    end
    You->>UI: Troubleshoot
    UI->>App: POST /api/troubleshoot
    Note over App,AG: one thread per layer that has incidents
    App->>AG: each agent gets only its own layer's logs
    AG->>G: role prompt + logs, JSON schema
    G-->>AG: AgentAnalysis
    App->>J: all AgentAnalysis reports
    J->>G: causal hierarchy prompt + reports
    G-->>J: JudgeVerdict
    App-->>UI: agent results + verdict
```

If no layer has an active incident, the War Room asks for all three agents anyway (`force_all_agents`), and each one gets a short "nothing to report" note instead of logs.

### Why the first alert matters

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cascade-timeline-dark.svg">
  <img alt="Timeline of the Zombie Transaction scenario. At T+0s a critical Code alert: JSONDecodeError, the thread exits without closing its DB connection; the Judge's root cause. At T+10s a Database warning: 15 connections asleep for over 10 seconds holding locks. At T+15s a critical Network alert: 503, no DB connections left in the pool. The last two are downstream symptoms." src="docs/images/cascade-timeline-light.svg" width="100%">
</picture>

Severity is a bad guide. In this scenario the network alert is critical and the database alert is only a warning, but both are side effects of a code bug ten seconds earlier. That's why the Judge is told to look for the event at T+0s and treat what follows as possible symptoms.

One detail worth knowing: the Judge doesn't read logs, so it only sees the times the specialists quote back as evidence. The specialists are asked to quote the log lines they rely on, and that's how the timestamps reach the Judge.

### How the Judge decides

These rules live in the Judge's prompt in [`sentinel/agents/judge.py`](sentinel/agents/judge.py). The model follows them; no plain code enforces them.

```mermaid
flowchart TD
    A[Three specialist reports] --> B{Code Auditor found a logic error?<br/>JSONDecodeError, KeyError, ValueError}
    B -- yes --> C[Root cause: Code]
    B -- no --> D{Code shows only connectivity errors?<br/>ConnectionRefused, Timeout, 503}
    D -- yes --> E{DBA sees deadlocks<br/>or sleeping connections over 10 s?}
    E -- yes --> F[Root cause: Database]
    E -- no --> G[Root cause: Network or infrastructure]
    D -- no --> H{DBA sees deadlock 1213<br/>or lock wait timeouts?}
    H -- yes --> F
    H -- no --> I[Earliest event, T+0s, decides]
```

The order follows how outages usually spread. A logic error breaks things however healthy the servers are, so it's checked first. Database locks come next, because they make the network look slow. The network gets the blame last, because it is most often the symptom.

### What the agents must return

Every model call asks Gemini for JSON in a fixed shape, then checks the reply with Pydantic. Each call gets three tries, with a longer pause after each failure.

| Model | Field | What it holds |
| --- | --- | --- |
| `AgentAnalysis` | `status` | `Critical`, `Warning` or `Healthy` |
| | `hypothesis` | One sentence on what went wrong |
| | `evidence_cited` | Lines quoted from the logs (at least one) |
| | `confidence_score` | 0.0 to 1.0 |
| | `reasoning` | The longer explanation |
| `JudgeVerdict` | `root_cause_headline` | One sentence on the failure |
| | `root_cause_agent` | Which specialist found the real cause |
| | `scenarios_logic` | The chain: trigger, mechanism, symptom |
| | `remediation_plan` | The specific fix |

The Code Auditor has one extra rule: patterns like a full table scan, a memory leak or an unclosed connection must be marked `Critical`, never `Warning`. That keeps a real cause from being outranked by a louder symptom in another layer.

### Data model

```mermaid
erDiagram
    incidents {
        INTEGER id PK
        TEXT category "Database, Network or Code"
        TEXT alert_name
        TEXT severity "CRITICAL, WARNING, HEALTHY"
        TEXT triggered_agents "JSON list"
        TEXT logs "JSON: db, network, app_code_diff"
        TIMESTAMP received_at
        TEXT status "active or cleared"
        TIMESTAMP created_at
    }
```

Each incident has room for all three kinds of log, and a simulated alert fills in only its own. When a specialist runs, it reads just its own field: the DBA reads `db`, the Network Engineer reads `network`, and the Code Auditor reads `app_code_diff`. That's how the isolation works.

The database file is `state/war_room.db`. It's created on first start and ignored by git.

### Where it runs

```mermaid
flowchart LR
    subgraph local["On your machine: python run.py"]
        B1[Browser] --> M1["sentinel/app.py :8000<br/>API + built UI"]
        M1 -->|alerts| W1["sentinel/webhook.py :8001"]
        W1 --> S1[("state/war_room.db")]
        M1 --> S1
    end
    subgraph vercel["On Vercel"]
        B2[Browser] --> ST["Static files<br/>web/build"]
        B2 -->|"/api/*"| F["api/index.py<br/>Mangum + sentinel/app.py"]
    end
```

Locally, `run.py` builds the UI if needed and starts both servers. On Vercel, [`vercel.json`](vercel.json) builds `web/` into static files and sends every `/api/*` request to one Python function. The full chaos-to-verdict loop needs the alert receiver and a writable disk, so it runs locally. See [Limits](#limits).

### Design decisions

- **Specialists can't see each other.** If the DBA could read the network logs, it would start explaining the 503s too. Keeping each agent to one layer gives three independent opinions, and that's what makes the Judge's job worth doing.
- **A separate Judge.** The specialists answer "what is wrong in my layer". The Judge only answers "which of these came first and caused the rest". Splitting the two keeps each prompt short and focused.
- **Fixed JSON shapes.** Free text is hard to compare across agents. With a schema, the UI can show a confidence bar and quoted evidence, and the Judge gets the same fields from everyone.
- **Alerts go through a real HTTP receiver.** The simulator could write to SQLite directly. Going through `/webhook/trigger` means a real monitoring tool could be pointed at Sentinel later without changing the rest.
- **SQLite.** It's one file, needs no setup, and both local servers can use it at once. For a demo on one machine, a database server would be extra work with no gain.
- **Threads for the agents.** The Gemini SDK calls block, so a small thread pool runs the three specialists side by side.

## The built-in scenarios

The delay is how long the simulator waits before sending each alert, so arrival times add up.

| Scenario | Code alert | Database alert | Network alert | Intended root cause |
| --- | --- | --- | --- | --- |
| Classic DB Deadlock | Health check passes (sent first) | Deadlock, error 1213 (+1 s) | 504 gateway timeout (+4 s) | Database |
| Cascading Table Lock | Full table scan on `orders` (sent first) | Inserts blocked 5 s (+5 s) | Latency 5200 ms (+11 s) | Code |
| Zombie Transaction | JSONDecodeError, connection left open (sent first) | 15 sleeping connections (+10 s) | 503, pool empty (+25 s) | Code |

To add your own, add an entry to `SCENARIOS` in [`sentinel/incidents/scenarios.py`](sentinel/incidents/scenarios.py). Each alert needs `source` (`CODE`, `DATABASE` or `NETWORK`), `alert_name`, `severity`, `delay` in seconds, and `logs`. The UI picks it up on the next page load.

## Tech stack

| Tool | Why it's here |
| --- | --- |
| FastAPI | Async routes, request checking through Pydantic, and built-in API docs at `/docs` |
| Pydantic | One definition of each answer shape, used both to ask Gemini and to check its reply |
| Google Gemini (`google-generativeai`) | Returns JSON that follows a response schema; the code picks an available model on first use |
| SQLite | A single file shared by the two local servers |
| React 18 + Vite | Quick builds; Vite outputs the static files that FastAPI or Vercel serve |
| Tailwind (precompiled) | All styling lives in `web/src/index.css`, built ahead of time |
| Mangum | Lets the same FastAPI app run as a Vercel serverless function |

## Repo layout

```text
.
├── api/
│   └── index.py              Vercel's entry point. vercel.json routes /api/* here, so the path stays fixed.
├── sentinel/                 The Python backend.
│   ├── app.py                Main server (:8000): every /api route, and serves the built UI.
│   ├── webhook.py            Alert receiver (:8001): stores incoming alerts.
│   ├── agents/               The AI side.
│   │   ├── specialists.py    DBA, Network Engineer and Code Auditor: one class, three role prompts.
│   │   ├── judge.py          Reads the three reports and names the root cause.
│   │   ├── schemas.py        AgentAnalysis and JudgeVerdict, the shapes every answer must fit.
│   │   ├── gemini.py         Gemini client setup and model picking.
│   │   └── gemini_schema.py  Removes schema keywords Gemini doesn't accept.
│   └── incidents/            The data side.
│       ├── store.py          SQLite reads and writes.
│       └── scenarios.py      The chaos scenarios.
├── web/                      The React app (Vite).
│   ├── index.html
│   └── src/
│       ├── main.tsx          Mounts the app.
│       ├── App.tsx           Header and the three tabs.
│       ├── components/
│       │   ├── AboutSection.tsx    About tab (static).
│       │   ├── ChaosSimulator.tsx  Lists and fires scenarios.
│       │   └── WarRoom.tsx         Live incidents, agent reports and the verdict.
│       ├── assets/           Images used by the About tab.
│       └── index.css         Precompiled Tailwind. Classes not already in it won't work until it's rebuilt.
├── docs/images/              Pictures and diagrams for this README.
├── run.py                    One command to build the UI and start both servers.
├── requirements.txt          Python packages.
├── requirements-vercel.txt   Same list plus mangum, from the first Vercel setup.
└── vercel.json               Build command, output folder and /api routing for Vercel.
```

The backend is split by what each part is about, so you can find things by asking one question: is this about the agents, or about the incidents they read? The two servers sit at the top of `sentinel/` because they are the two things you start.

## Run it locally

You need Python 3.10+, Node 18+ with npm, and a [Google Gemini API key](https://aistudio.google.com/app/apikey).

```bash
git clone https://github.com/arjunitdev/War-Room-Multi-Agent-RCA-System.git
cd War-Room-Multi-Agent-RCA-System

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

echo "GOOGLE_API_KEY=your-key-here" > .env

python run.py
```

The first time, `run.py` installs and builds the React app. Then it starts the alert receiver on port 8001 and the main server on port 8000. Open http://localhost:8000, run a scenario in the Chaos Simulator, then press Troubleshoot in the War Room.

Other ways to start it:

| Command | What it does |
| --- | --- |
| `python run.py --build` | Rebuilds the UI first, then starts both servers |
| `python run.py --webhook-only` | Only the alert receiver |
| `python run.py --main-only` | Only the main server (the UI must already be built) |
| `python -m sentinel.app` | The main server by itself, from the repo root |
| `python -m sentinel.webhook` | The alert receiver by itself, from the repo root |
| `uvicorn sentinel.app:app --reload --port 8000` | The main server, reloading as you edit Python |

When you change the React code, run `npm run build` inside `web/` and reload http://localhost:8000. The Vite dev server (`npm run dev`, port 3000) has no proxy for `/api`, so the tabs can't reach the backend from there.

## API

Main server, port 8000. Interactive docs are at http://localhost:8000/docs.

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/config` | Whether `GOOGLE_API_KEY` is set on the server |
| GET | `/api/scenarios` | Every scenario and its alerts |
| POST | `/api/scenarios/execute` | Clears active incidents, then fires a scenario. Body: `{"scenario_name": "Zombie Transaction"}` |
| GET | `/api/incidents/status` | Active incidents grouped by layer |
| POST | `/api/incidents/clear` | Marks every active incident cleared |
| POST | `/api/troubleshoot` | Runs the specialists and the Judge. Body: `{"force_all_agents": false}` |

Alert receiver, port 8001.

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/webhook/trigger` | Stores one alert. Body: `alert_name`, `severity`, `source`, and `logs` with `db`, `network`, `app_code_diff` |
| POST | `/webhook/clear` | Clears all active incidents |
| POST | `/webhook/clear/{category}` | Clears one layer: `Database`, `Network` or `Code` |
| GET | `/incidents/current` | Active incidents grouped by layer |
| GET | `/health` | Health check |

To send your own alert without the simulator:

```bash
curl -X POST http://localhost:8001/webhook/trigger \
  -H "Content-Type: application/json" \
  -d '{"alert_name": "DB-Deadlock-Critical", "severity": "CRITICAL", "source": "DATABASE",
       "logs": {"db": "ERROR 1213: Deadlock found", "network": "", "app_code_diff": ""}}'
```

## Limits

- **The logs are scripted.** Sentinel reads the alerts it is sent; it doesn't connect to real monitoring yet. The receiver's endpoint is where that would plug in.
- **The verdict comes from a language model.** The causal rules are in the Judge's prompt, so treat the verdict as a strong first opinion, not proof.
- **The full loop is local.** On Vercel the disk is read-only and the alert receiver doesn't run, so the hosted site can show the app but can't store new alerts. Run it locally for the whole flow.
- **One machine, one incident at a time.** Firing a scenario clears whatever was active, and everything lives in one SQLite file.

## Author

Built by **Arjun Selvam**. [LinkedIn](https://www.linkedin.com/in/arjun-selvam/) · [Portfolio](https://arjunpage.vercel.app) · [GitHub](https://github.com/arjunitdev)
