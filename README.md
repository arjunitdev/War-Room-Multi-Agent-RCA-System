<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
    <img alt="Sentinel: three AI specialists look at an outage from their own corner, and a fourth, the Judge, works out which alert started it." src="docs/images/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <b>When everything breaks at once, Sentinel tells you what broke first.</b>
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ"><img alt="Watch the demo on YouTube" src="https://img.shields.io/badge/demo-watch%20on%20YouTube-FF0000?logo=youtube&logoColor=white"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React%2019-20232A?logo=react&logoColor=61DAFB">
  <img alt="Gemini 3.8 Flash" src="https://img.shields.io/badge/Gemini%203.8%20Flash-8E75B2?logo=googlegemini&logoColor=white">
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=4VkltiEfwuQ">Demo video</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#run-it-yourself">Run it yourself</a> ·
  <a href="docs/ARCHITECTURE.md">Full system design</a> ·
  <a href="https://sentinel-five-pi.vercel.app">Live site</a>
</p>

<p align="center">
  <img alt="Sentinel's About tab: the headline 'Autonomous Root Cause Analysis. Separating Signal from Noise.' above two cards, 'The Current Reality' and 'The Sentinel Approach', with About, Chaos Simulator and War Room tabs at the top." src="docs/images/about-page.png" width="90%">
</p>

## What is Sentinel?

Think of a car's dashboard when something goes wrong. The engine light, the battery light and the temperature light all come on together. Only one of them is the real problem. The others lit up because of it.

Websites work the same way. One small bug can make the database slow, which makes the website time out, which sets off a pile of alarms. People then spend hours arguing about which alarm matters.

Sentinel sorts it out with AI:

1. **Three AI experts each look at one area.** One checks the database, one checks the network, one checks the code. None of them can see the others' notes, so nobody copies anybody.
2. **An AI Judge reads their reports.** It asks one question: which problem happened first?
3. **You get the answer.** The real cause, how it spread, and the exact fix.

## How it works

```mermaid
flowchart LR
    A["Alarms go off<br/>database, network, code"] --> B["3 AI experts<br/>each checks one area"]
    B --> C["AI Judge<br/>finds what broke first"]
    C --> D["You get<br/>the cause and the fix"]
```

Under the hood it's one small web app:

- **The website** ([`web/`](web/)) has three tabs. **Chaos Simulator** sets off a fake outage. **War Room** shows the alarms as they arrive and runs the AI. **About** explains the idea.
- **The server** ([`sentinel/app.py`](sentinel/app.py)) receives alarms, stores them, and runs the AI.
- **The AI agents** ([`sentinel/agents/`](sentinel/agents/)) are the three experts and the Judge. All four run on Google Gemini, and the three experts work at the same time.
- **The database** ([`sentinel/incidents/store.py`](sentinel/incidents/store.py)) is a single SQLite file that keeps the alarms.

Want the full picture, with diagrams of every step? Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="Architecture diagram. The browser talks to one FastAPI server that holds the API, the chaos simulator and the alert inbox. Alerts are saved to SQLite. Troubleshoot runs the DBA, Network Engineer and Code Auditor agents at the same time; their reports go to the Judge, all four call Google Gemini, and the verdict goes back to the browser." src="docs/images/architecture-light.svg" width="100%">
</picture>

## Built with

| Part | Tool | Why |
| --- | --- | --- |
| AI | Google Gemini 3.8 Flash, through the `google-genai` SDK | Fast, and it can answer in an exact JSON shape |
| AI answers | Pydantic | Every AI answer is checked before you see it |
| Server | FastAPI, fully async | The three experts run side by side instead of one after another |
| Website | React 19 and Vite 8 | Quick to build, quick to load |
| Python tooling | uv, `pyproject.toml` and a lock file | One command installs the exact same versions everywhere |
| Hosting | Vercel | The whole app deploys as one function, no extra setup |

## Run it yourself

You need [uv](https://docs.astral.sh/uv/), Node.js 22 or newer, and a free [Gemini API key](https://aistudio.google.com/app/apikey).

```bash
git clone https://github.com/arjunitdev/War-Room-Multi-Agent-RCA-System.git
cd War-Room-Multi-Agent-RCA-System

echo "GOOGLE_API_KEY=your-key-here" > .env
uv sync
uv run python run.py
```

Open http://localhost:8000. Go to **Chaos Simulator**, pick "Zombie Transaction" and run it. Then open **War Room** and press **Troubleshoot**.

Working on the website? Run `uv run python run.py --reload` in one terminal and `npm run dev` inside `web/` in another, then open http://localhost:3000. Your changes show up as you save.

## Author

Built by **Arjun Selvam**. [LinkedIn](https://www.linkedin.com/in/arjun-selvam/) · [Portfolio](https://arjunpage.vercel.app) · [GitHub](https://github.com/arjunitdev)
