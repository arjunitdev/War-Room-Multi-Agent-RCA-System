# How Sentinel works, in detail

This is the long version of the README's "How it works". It covers every moving part, why it's built that way, and what each file does.

- [The big picture](#the-big-picture)
- [One full run, step by step](#one-full-run-step-by-step)
- [Why the first alert matters](#why-the-first-alert-matters)
- [How the Judge decides](#how-the-judge-decides)
- [What the agents must return](#what-the-agents-must-return)
- [Data model](#data-model)
- [Where it runs](#where-it-runs)
- [Design decisions](#design-decisions)
- [The built-in scenarios](#the-built-in-scenarios)
- [API](#api)
- [Every file, explained](#every-file-explained)
- [Limits](#limits)

## The big picture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/architecture-dark.svg">
  <img alt="Architecture diagram. The browser fires a scenario at the API (1). The chaos simulator starts (2) and sends each alert to the alert inbox after its delay (3). The inbox saves it to SQLite (4). The API reads active incidents (5). Troubleshoot runs the DBA, Network Engineer and Code Auditor at the same time (6); their reports go to the Judge, all four call Google Gemini, and the verdict goes back to the API (7). A monitoring tool can also send real alerts to the inbox." src="images/architecture-light.svg" width="100%">
</picture>

Everything runs in one FastAPI app, [`sentinel/app.py`](../sentinel/app.py). It has four jobs:

1. **API** (`/api/*`): the React app talks only to this.
2. **Chaos simulator** (`fire_alerts()` in `app.py`): sends a scenario's alerts one by one, waiting the scenario's delay between them.
3. **Alert inbox** (`/webhook/trigger`, in [`sentinel/webhook.py`](../sentinel/webhook.py)): the one way alerts get in. The simulator calls the same `ingest()` function a real monitoring tool would reach over HTTP, so fake and real alerts take the same path.
4. **The React app**: every other URL returns the built files from `web/build`.

The numbers in the picture:

1. You start a scenario in the browser.
2. The API starts the simulator in the background and answers right away.
3. The simulator hands each alert to the inbox, a few seconds apart.
4. The inbox tags the alert Database, Network or Code from its `source` field and saves it.
5. The War Room asks the API for active incidents every 2 seconds.
6. Troubleshoot starts one specialist per layer that has incidents. They all run at the same time with `asyncio.gather`.
7. The Judge reads their reports and returns one verdict.

## One full run, step by step

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant UI as React app
    participant API as API (/api)
    participant SIM as Chaos simulator
    participant IN as Alert inbox
    participant DB as SQLite
    participant AG as Specialists x3
    participant J as Judge
    participant G as Gemini

    You->>UI: Run "Zombie Transaction"
    UI->>API: POST /api/scenarios/execute
    API->>DB: mark old incidents cleared
    API-->>UI: started, 3 payloads
    API-)SIM: run in the background
    loop each alert, after its delay
        SIM->>IN: ingest(alert)
        IN->>DB: INSERT incident (layer from source)
    end
    loop every 2 seconds
        UI->>API: GET /api/incidents/status
        API->>DB: SELECT active incidents
    end
    You->>UI: Troubleshoot
    UI->>API: POST /api/troubleshoot
    Note over API,AG: all specialists at once (asyncio.gather)
    API->>AG: each gets only its own layer's logs
    AG->>G: role prompt + logs, Pydantic schema
    G-->>AG: AgentAnalysis
    API->>J: every AgentAnalysis
    J->>G: causal rules + reports
    G-->>J: JudgeVerdict
    API-->>UI: agent results + verdict
```

If no layer has an active incident, the War Room asks for all three agents anyway (`force_all_agents`). Each one then gets a short "nothing to report" note instead of logs.

## Why the first alert matters

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/cascade-timeline-dark.svg">
  <img alt="Timeline of the Zombie Transaction scenario. At T+0s a critical Code alert: JSONDecodeError, the thread exits without closing its DB connection; the Judge's root cause. At T+10s a Database warning: 15 connections asleep for over 10 seconds holding locks. At T+15s a critical Network alert: 503, no DB connections left in the pool. The last two are downstream symptoms." src="images/cascade-timeline-light.svg" width="100%">
</picture>

Severity is a bad guide. Here the network alert is critical and the database alert is only a warning, but both are side effects of a code bug ten seconds earlier. That's why the Judge is told to find the event at T+0s and treat what follows as possible symptoms.

The Judge doesn't read logs, so it only sees the times the specialists quote back as evidence. The specialists are asked to quote the lines they rely on, which is how the timestamps reach the Judge.

## How the Judge decides

These rules live in the Judge's instructions in [`sentinel/agents/judge.py`](../sentinel/agents/judge.py). The model follows them; no plain code enforces them.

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

The order follows how outages usually spread. A logic error breaks things however healthy the servers are, so it's checked first. Database locks come next, because they make the network look slow. The network gets the blame last, because it's most often the symptom.

## What the agents must return

Every call goes through `generate_structured()` in [`sentinel/agents/gemini.py`](../sentinel/agents/gemini.py). It passes a Pydantic class to Gemini as the response schema, then validates the reply against the same class. A call gets three tries, with a longer pause after each failure, and a 90-second timeout per try.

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

The minimum lengths, the 0 to 1 range and "at least one quote" are Pydantic validators in [`schemas.py`](../sentinel/agents/schemas.py), not JSON schema keywords. Gemini gets a plain schema, and Pydantic still rejects a reply that breaks a rule, which then counts as a failed try.

The Code Auditor has one extra rule: a full table scan, a memory leak or an unclosed connection must be marked `Critical`, never `Warning`. That keeps a real cause from being outranked by a louder symptom in another layer.

Both agents use `gemini-3.8-flash` by default. Set `SENTINEL_SPECIALIST_MODEL` or `SENTINEL_JUDGE_MODEL` to try another model without touching code.

## Data model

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

Each incident has room for three kinds of log, and a simulated alert fills in only its own. A specialist reads just its own field: the DBA reads `db`, the Network Engineer reads `network`, and the Code Auditor reads `app_code_diff`. That's how the isolation works.

Clearing an incident sets its status to `cleared` instead of deleting the row. The file is `state/war_room.db` on your machine and `/tmp/sentinel/war_room.db` on Vercel.

## Where it runs

```mermaid
flowchart LR
    subgraph local["On your machine: python run.py"]
        B1[Browser] --> S1["sentinel/app.py<br/>localhost:8000"]
        S1 --> D1[("state/war_room.db")]
    end
    subgraph vercel["On Vercel"]
        B2[Browser] --> F["One Python function<br/>sentinel.app:app"]
        F --> D2[("/tmp/sentinel/war_room.db")]
    end
```

Locally, `run.py` builds the React app if needed and starts the server. On Vercel, [`pyproject.toml`](../pyproject.toml) points `tool.vercel.entrypoint` at `sentinel.app:app`, and [`vercel.json`](../vercel.json) builds `web/` first. The whole app runs as one Vercel Function, so the API, the inbox and the UI share one URL.

## Design decisions

- **Specialists can't see each other.** If the DBA could read the network logs, it would start explaining the 503s too. One layer per agent gives three independent opinions, and that's what makes the Judge's job worth doing.
- **A separate Judge.** The specialists answer "what's wrong in my layer". The Judge only answers "which of these came first and caused the rest". Splitting the two keeps each prompt short.
- **Fixed JSON shapes.** Free text is hard to compare. With a schema, the UI can show a confidence bar and quoted evidence, and the Judge gets the same fields from everyone.
- **One inbox for every alert.** The simulator could write to SQLite directly. Going through `ingest()` means a real monitoring tool pointed at `/webhook/trigger` takes exactly the same path.
- **One server.** An earlier version ran the inbox as a second server on port 8001. Folding it into the main app means one command to run, one URL to deploy, and no hard-coded `localhost` call that breaks on Vercel.
- **Async all the way.** The agents use the async Gemini client and `asyncio.gather`, and the simulator waits with `asyncio.sleep`, so a 25-second scenario never blocks the War Room's polling.
- **SQLite.** One file, no setup. For a demo on one machine, a database server would be extra work for no gain.

## The built-in scenarios

The delay is how long the simulator waits before each alert, so arrival times add up.

| Scenario | Code alert | Database alert | Network alert | Intended root cause |
| --- | --- | --- | --- | --- |
| Classic DB Deadlock | Health check passes (sent first) | Deadlock, error 1213 (+1 s) | 504 gateway timeout (+4 s) | Database |
| Cascading Table Lock | Full table scan on `orders` (sent first) | Inserts blocked 5 s (+5 s) | Latency 5200 ms (+11 s) | Code |
| Zombie Transaction | JSONDecodeError, connection left open (sent first) | 15 sleeping connections (+10 s) | 503, pool empty (+25 s) | Code |

To add your own, add an entry to `SCENARIOS` in [`sentinel/incidents/scenarios.py`](../sentinel/incidents/scenarios.py). Each alert needs `source` (`CODE`, `DATABASE` or `NETWORK`), `alert_name`, `severity`, `delay` in seconds, and `logs`. The UI picks it up on the next page load.

## API

Everything is on one server. Interactive docs are at http://localhost:8000/docs.

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/config` | Whether a Gemini key is set on the server |
| GET | `/api/scenarios` | Every scenario and its alerts |
| POST | `/api/scenarios/execute` | Clears active incidents, then fires a scenario. Body: `{"scenario_name": "Zombie Transaction"}` |
| GET | `/api/incidents/status` | Active incidents grouped by layer |
| POST | `/api/incidents/clear` | Marks every active incident cleared |
| POST | `/api/troubleshoot` | Runs the specialists and the Judge. Body: `{"force_all_agents": false}`, plus `api_key` if the server has none |
| POST | `/webhook/trigger` | Stores one alert. Body: `alert_name`, `severity`, `source`, and `logs` with `db`, `network`, `app_code_diff` |
| POST | `/webhook/clear` | Clears all active incidents |
| POST | `/webhook/clear/{category}` | Clears one layer: `Database`, `Network` or `Code` |

Send your own alert:

```bash
curl -X POST http://localhost:8000/webhook/trigger \
  -H "Content-Type: application/json" \
  -d '{"alert_name": "DB-Deadlock-Critical", "severity": "CRITICAL", "source": "DATABASE",
       "logs": {"db": "ERROR 1213: Deadlock found", "network": "", "app_code_diff": ""}}'
```

## Every file, explained

```text
.
├── sentinel/                 The Python backend.
│   ├── app.py                The server: API, chaos simulator, serves the React app.
│   ├── webhook.py            The alert inbox. ingest() stores one alert.
│   ├── agents/               The AI side.
│   │   ├── gemini.py         Gemini client, model names, and the one structured-call helper.
│   │   ├── specialists.py    DBA, Network Engineer and Code Auditor: one class, three role prompts.
│   │   ├── judge.py          Reads the three reports and names the root cause.
│   │   └── schemas.py        AgentAnalysis and JudgeVerdict, the shapes every answer must fit.
│   └── incidents/            The data side.
│       ├── store.py          SQLite reads and writes.
│       └── scenarios.py      The chaos scenarios.
├── web/                      The React app (React 19, Vite 8).
│   ├── index.html
│   ├── vite.config.ts        Build settings, and the dev proxy to the server.
│   └── src/
│       ├── main.tsx          Mounts the app.
│       ├── App.tsx           Header and the three tabs.
│       ├── components/
│       │   ├── AboutSection.tsx    About tab (static).
│       │   ├── ChaosSimulator.tsx  Lists and fires scenarios.
│       │   └── WarRoom.tsx         Live incidents, agent reports and the verdict.
│       ├── assets/           Images used by the About tab.
│       └── index.css         Precompiled Tailwind. Classes not already in it won't work until it's rebuilt.
├── docs/                     This file and the README's pictures.
├── run.py                    One command to build the UI and start the server.
├── pyproject.toml            Python dependencies, and the entry point Vercel loads.
├── uv.lock                   Exact Python versions, so every install matches.
└── vercel.json               Tells Vercel it's a FastAPI app and how to build web/.
```

The backend is split by what each part is about, so you can find things with one question: is this about the agents, or about the incidents they read?

## Limits

- **The logs are scripted.** Sentinel reads what it's sent; it doesn't connect to real monitoring yet. `/webhook/trigger` is where that would plug in.
- **The verdict comes from a language model.** The causal rules are in the Judge's instructions, so treat the verdict as a strong first opinion, not proof.
- **The hosted database is temporary.** On Vercel, SQLite lives in `/tmp` on one function instance. A cold start wipes it, and if Vercel splits traffic across instances, the War Room may not see every alert. A shared database such as Postgres would fix that.
- **One incident at a time.** Firing a scenario clears whatever was active.
