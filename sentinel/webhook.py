"""Alert inbox: the one way alerts get into Sentinel.

POST /webhook/trigger takes one alert, works out its layer (Database, Network
or Code) from the `source` field, and saves it to the incident store. The
chaos simulator uses the same `ingest()` function, so a simulated alert and a
real one from a monitoring tool take exactly the same path.
"""

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from sentinel.incidents.store import clear_all_incidents, clear_category_incidents, save_incident

logger = logging.getLogger(__name__)

# Which specialist owns which layer.
AGENT_FOR_CATEGORY = {"Database": "DBA", "Network": "Network Engineer", "Code": "Code Auditor"}


class Alert(BaseModel):
    """One alert, as a monitoring tool would send it."""

    alert_name: str
    severity: str
    source: str  # DATABASE, NETWORK or CODE
    logs: dict[str, str]  # keys: db, network, app_code_diff


def category_for(alert: Alert) -> str:
    """Use `source` first; fall back to hints in the alert name."""
    by_source = {"DATABASE": "Database", "NETWORK": "Network", "CODE": "Code"}
    if alert.source.upper() in by_source:
        return by_source[alert.source.upper()]

    name = alert.alert_name
    lowered = name.lower()
    if "network" in lowered or name.startswith("NET_"):
        return "Network"
    if "database" in lowered or "db_" in lowered or name.startswith("DB_"):
        return "Database"
    if "code" in lowered or name.startswith("CODE_"):
        return "Code"
    logger.warning("Could not place alert %r (source %r) in a layer", name, alert.source)
    return "Unknown"


def ingest(alert: Alert) -> dict:
    """Store one alert and say which specialist will read it."""
    category = category_for(alert)
    agents = [AGENT_FOR_CATEGORY[category]] if category in AGENT_FOR_CATEGORY else []
    incident_id = save_incident(
        category=category,
        alert_name=alert.alert_name,
        severity=alert.severity,
        triggered_agents=agents,
        logs=alert.logs,
    )
    logger.info("Alert %r stored as incident %s (%s)", alert.alert_name, incident_id, category)
    return {"incident_id": incident_id, "category": category, "triggered_agents": agents}


router = APIRouter(prefix="/webhook", tags=["alert inbox"])


@router.post("/trigger")
async def trigger(alert: Alert):
    """Receive one alert from a monitoring tool or the chaos simulator."""
    try:
        stored = ingest(alert)
    except Exception as error:
        logger.exception("Could not store alert")
        raise HTTPException(status_code=500, detail=str(error)) from error
    return {"status": "success", "message": f"Incident '{alert.alert_name}' received and stored", **stored}


@router.post("/clear")
async def clear_all():
    """Mark every active incident as cleared."""
    return {"status": "success", "count": clear_all_incidents()}


@router.post("/clear/{category}")
async def clear_one_layer(category: str):
    """Mark one layer's active incidents as cleared: Database, Network or Code."""
    return {"status": "success", "count": clear_category_incidents(category)}
