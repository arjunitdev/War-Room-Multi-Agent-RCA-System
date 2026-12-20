"""Sentinel's server: the API, the alert inbox and the built React app, in one FastAPI app.

- /api/scenarios*      list and fire chaos scenarios
- /api/incidents*      read and clear what's been received
- /api/troubleshoot    run the three specialists at once, then the Judge
- /webhook/*           the alert inbox (sentinel/webhook.py)
- everything else      the React app from web/build

Run it locally with `uvicorn sentinel.app:app --reload` from the repo root.
On Vercel, pyproject.toml points at this same `app`.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before the agent imports, so model overrides in .env apply

from fastapi import BackgroundTasks, FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from sentinel.agents.gemini import get_client, resolve_api_key  # noqa: E402
from sentinel.agents.judge import JudgeAgent  # noqa: E402
from sentinel.agents.schemas import AgentAnalysis  # noqa: E402
from sentinel.agents.specialists import (  # noqa: E402
    CODE_AUDITOR_ROLE,
    DBA_ROLE,
    NETWORK_ROLE,
    SpecialistAgent,
)
from sentinel.incidents.scenarios import get_scenario, list_all_scenarios  # noqa: E402
from sentinel.incidents.store import clear_all_incidents, get_active_incidents, init_db  # noqa: E402
from sentinel.webhook import Alert, ingest  # noqa: E402
from sentinel.webhook import router as webhook_router  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("sentinel")

WEB_BUILD = Path(__file__).resolve().parents[1] / "web" / "build"
LAYERS = ("Network", "Database", "Code")

# Each layer has one specialist, and each specialist reads one log field.
SPECIALISTS = {
    "Network": (SpecialistAgent("Network Engineer", NETWORK_ROLE), "network"),
    "Database": (SpecialistAgent("DBA", DBA_ROLE), "db"),
    "Code": (SpecialistAgent("Code Auditor", CODE_AUDITOR_ROLE), "app_code_diff"),
}
LOG_FIELD_FOR_SOURCE = {"CODE": "app_code_diff", "DATABASE": "db", "NETWORK": "network"}
NOTHING_TO_REPORT = {
    "Network": "No active network incidents. The network looks healthy.",
    "Database": "No active database incidents. Connections and queries look normal.",
    "Code": "No active code incidents. The application looks stable.",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if not WEB_BUILD.exists():
        logger.warning("No React build at %s. Run `npm run build` in web/ to serve the UI.", WEB_BUILD)
    yield


app = FastAPI(
    title="Sentinel",
    description="Multi-agent root cause analysis for cascading failures.",
    version="4.0.0",
    lifespan=lifespan,
)
app.include_router(webhook_router)


# ---------- request and response shapes ----------

class ScenarioRequest(BaseModel):
    scenario_name: str


class TroubleshootRequest(BaseModel):
    api_key: str | None = None  # only used when the server has no GOOGLE_API_KEY
    force_all_agents: bool = False


class IncidentOut(BaseModel):
    id: str | None
    alert_name: str
    severity: str
    category: str
    received_at: str
    logs: dict[str, str]


class StatusOut(BaseModel):
    total_incidents: int
    incidents_by_category: dict[str, list[IncidentOut]]
    last_check: str
    has_active_incidents: bool


class AgentResultOut(BaseModel):
    agent_name: str
    status: str
    hypothesis: str
    confidence_score: float
    evidence_cited: list[str]
    reasoning: str
    timestamp: str


# ---------- health and config ----------

@app.get("/api/health")
async def health():
    return {"status": "healthy", "service": "sentinel"}


@app.get("/api/config")
async def config():
    configured = bool(resolve_api_key())
    return {"api_key_configured": configured, "api_key_source": "environment" if configured else "none"}


# ---------- chaos scenarios ----------

@app.get("/api/scenarios")
async def scenarios():
    return {
        "scenarios": [
            {
                "name": name,
                "description": f"Scenario with {len(get_scenario(name))} sequential payloads",
                "payloads": get_scenario(name),
            }
            for name in list_all_scenarios()
        ]
    }


@app.post("/api/scenarios/execute")
async def run_scenario(request: ScenarioRequest, background: BackgroundTasks):
    """Clear the board, then fire the scenario's alerts in the background, with their delays."""
    try:
        payloads = get_scenario(request.scenario_name)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Scenario '{request.scenario_name}' not found") from error

    cleared = clear_all_incidents()
    background.add_task(fire_alerts, payloads)
    return {
        "status": "started",
        "scenario": request.scenario_name,
        "total_payloads": len(payloads),
        "cleared_incidents": cleared,
        "message": f"Executing scenario '{request.scenario_name}' with {len(payloads)} payloads",
    }


async def fire_alerts(payloads: list[dict]) -> None:
    """Send each alert to the inbox after its delay. asyncio.sleep keeps the server responsive meanwhile."""
    for payload in payloads:
        if payload.get("delay", 0) > 0:
            await asyncio.sleep(payload["delay"])
        logs = {"db": "", "network": "", "app_code_diff": ""}
        logs[LOG_FIELD_FOR_SOURCE[payload["source"]]] = payload["logs"]
        ingest(Alert(alert_name=payload["alert_name"], severity=payload["severity"], source=payload["source"], logs=logs))


# ---------- incidents ----------

@app.get("/api/incidents/status", response_model=StatusOut)
async def incident_status():
    active = get_active_incidents()
    by_layer = {
        layer: [
            IncidentOut(
                id=str(i.get("id", "")),
                alert_name=i.get("alert_name", "Unknown"),
                severity=i.get("severity", "UNKNOWN"),
                category=i.get("category", layer),
                received_at=i.get("received_at", ""),
                logs=i.get("logs", {}),
            )
            for i in active.get(layer, [])
        ]
        for layer in LAYERS
    }
    total = sum(len(v) for v in by_layer.values())
    return StatusOut(
        total_incidents=total,
        incidents_by_category=by_layer,
        last_check=datetime.now().isoformat(),
        has_active_incidents=total > 0,
    )


@app.post("/api/incidents/clear")
async def clear_incidents():
    return {"status": "success", "message": "All incidents cleared", "count": clear_all_incidents()}


# ---------- the analysis ----------

def logs_for(layer: str, incidents: list[dict]) -> str:
    """Join one layer's incidents into the text its specialist reads. Other layers' logs never get in."""
    field = SPECIALISTS[layer][1]
    return "\n\n".join(
        f"=== Incident {n}: {i.get('alert_name', 'Unknown')} (Severity: {i.get('severity', 'UNKNOWN')}) ===\n"
        f"{i.get('logs', {}).get(field, '')}"
        for n, i in enumerate(incidents, 1)
    )


@app.post("/api/troubleshoot")
async def troubleshoot(request: TroubleshootRequest):
    """Run one specialist per layer that has incidents, all at once, then hand their reports to the Judge."""
    api_key = resolve_api_key(request.api_key)
    if not api_key:
        raise HTTPException(status_code=400, detail="No Gemini API key. Set GOOGLE_API_KEY or enter one in the War Room.")
    client = get_client(api_key)

    active = get_active_incidents()
    layers = [layer for layer in LAYERS if request.force_all_agents or active.get(layer)]
    if not layers:
        return {
            "status": "no_analysis_needed",
            "message": "No active incidents found and force_all_agents is False",
            "agent_results": [],
            "judge_verdict": None,
        }

    async def run(layer: str) -> AgentAnalysis:
        agent = SPECIALISTS[layer][0]
        incidents = active.get(layer, [])
        return await agent.analyze(client, logs_for(layer, incidents) if incidents else NOTHING_TO_REPORT[layer])

    try:
        reports = await asyncio.gather(*(run(layer) for layer in layers))
    except Exception as error:
        logger.exception("A specialist failed")
        raise HTTPException(status_code=502, detail=f"A specialist agent failed: {error}") from error

    verdict, judge_error = None, None
    try:
        verdict = await JudgeAgent().decide(client, list(reports))
    except Exception as error:
        logger.exception("The Judge failed")
        judge_error = str(error)

    now = datetime.now().isoformat()
    return {
        "status": "success",
        "message": f"Analysis completed with {len(reports)} agents",
        "agent_results": [AgentResultOut(**r.model_dump(), timestamp=now) for r in reports],
        "judge_verdict": verdict.model_dump() if verdict else None,
        "judge_error": judge_error,
    }


# ---------- the React app ----------

if WEB_BUILD.exists():
    app.mount("/assets", StaticFiles(directory=WEB_BUILD / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def react_app(full_path: str):
        """Every other GET returns the React app, which picks the tab itself."""
        if full_path.startswith(("api/", "webhook/")):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(WEB_BUILD / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("sentinel.app:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
