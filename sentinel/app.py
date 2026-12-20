"""Sentinel's main server (port 8000).

- Serves the built React app from web/build.
- /api/scenarios*: lists and fires chaos scenarios. Each alert is POSTed to the
  webhook receiver (sentinel/webhook.py, port 8001), just like a real monitor would.
- /api/incidents*: reads and clears what the receiver stored.
- /api/troubleshoot: runs the three specialist agents in parallel, then the Judge.

Run it with `python -m sentinel.app` from the repo root.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
from dotenv import load_dotenv

from sentinel.incidents.scenarios import SCENARIOS, get_scenario, list_all_scenarios
from sentinel.agents.gemini import get_google_ai_client
from sentinel.agents.specialists import SpecialistAgent, DBA_ROLE, NETWORK_ROLE, CODE_AUDITOR_ROLE
from sentinel.agents.judge import JudgeAgent
from sentinel.agents.schemas import AgentAnalysis, JudgeVerdict
from sentinel.incidents.store import init_db, get_active_incidents, clear_all_incidents

# Load environment variables
try:
    load_dotenv(encoding='utf-8')
except Exception as e:
    logging.warning(f"Could not load .env file: {e}")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
WEBHOOK_URL = "http://localhost:8001/webhook/trigger"
FRONTEND_DIST_PATH = Path("web/build")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and check frontend build on startup."""
    logger.info("Initializing War Room application...")
    init_db()
    
    # Check if frontend is built
    if not FRONTEND_DIST_PATH.exists():
        logger.warning(f"Frontend build not found at {FRONTEND_DIST_PATH}")
        logger.warning("Run 'cd web && npm run build' to build the frontend")
    else:
        logger.info(f"Frontend build found at {FRONTEND_DIST_PATH}")
    
    logger.info("War Room application initialized")
    yield
    logger.info("Shutting down War Room application...")


# Initialize FastAPI app
app = FastAPI(
    title="War Room - Multi-Agent RCA System",
    description="Multi-agent root cause analysis system with chaos simulation",
    version="3.0.0",
    lifespan=lifespan
)

# Add CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # Vite dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic models
class ScenarioExecuteRequest(BaseModel):
    scenario_name: str


class TroubleshootRequest(BaseModel):
    api_key: Optional[str] = None  # Make API key optional
    force_all_agents: bool = False


class AgentAnalysisResponse(BaseModel):
    agent_name: str
    status: str
    hypothesis: str
    confidence_score: float
    evidence_cited: List[str]
    reasoning: str
    timestamp: str


class JudgeVerdictResponse(BaseModel):
    root_cause_headline: str
    root_cause_agent: str
    scenarios_logic: str
    remediation_plan: str


class IncidentResponse(BaseModel):
    id: Optional[str]
    alert_name: str
    severity: str
    category: str
    received_at: str
    logs: Dict[str, str]


class StatusResponse(BaseModel):
    total_incidents: int
    incidents_by_category: Dict[str, List[IncidentResponse]]
    last_check: str
    has_active_incidents: bool


# API Routes

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "war-room-main-app"}


@app.get("/api/config")
async def get_config():
    """Get application configuration."""
    api_key_available = bool(os.getenv("GOOGLE_API_KEY", ""))
    return {
        "api_key_configured": api_key_available,
        "api_key_source": "environment" if api_key_available else "none"
    }


@app.get("/api/scenarios")
async def get_scenarios():
    """Get all available chaos scenarios."""
    try:
        scenarios = []
        for name in list_all_scenarios():
            payloads = get_scenario(name)
            scenarios.append({
                "name": name,
                "description": f"Scenario with {len(payloads)} sequential payloads",
                "payloads": payloads
            })
        return {"scenarios": scenarios}
    except Exception as e:
        logger.error(f"Error getting scenarios: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/scenarios/execute")
async def execute_scenario(request: ScenarioExecuteRequest, background_tasks: BackgroundTasks):
    """Execute a chaos scenario by sending payloads to webhook server."""
    try:
        payloads = get_scenario(request.scenario_name)
        if not payloads:
            raise HTTPException(status_code=404, detail=f"Scenario '{request.scenario_name}' not found")
        
        # Clear existing incidents before executing new scenario
        clear_count = clear_all_incidents()
        logger.info(f"Cleared {clear_count} existing incidents before executing new scenario")
        
        # Execute scenario in background
        background_tasks.add_task(execute_scenario_background, payloads)
        
        return {
            "status": "started",
            "scenario": request.scenario_name,
            "total_payloads": len(payloads),
            "cleared_incidents": clear_count,
            "message": f"Executing scenario '{request.scenario_name}' with {len(payloads)} payloads"
        }
    except Exception as e:
        logger.error(f"Error executing scenario: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def execute_scenario_background(payloads: List[Dict[str, Any]]):
    """Execute scenario payloads in background."""
    try:
        for idx, payload in enumerate(payloads, 1):
            # Wait for delay (except first payload)
            if payload.get("delay", 0) > 0:
                logger.info(f"Waiting {payload['delay']}s before firing {payload['source']} alert...")
                time.sleep(payload["delay"])
            
            # Convert payload format for webhook
            webhook_payload = convert_payload_to_webhook_format(payload)
            
            # Send webhook
            logger.info(f"Sending {payload['source']} alert: {payload['alert_name']}...")
            
            try:
                response = requests.post(
                    WEBHOOK_URL,
                    json=webhook_payload,
                    headers={"Content-Type": "application/json"},
                    timeout=10
                )
                
                if response.status_code == 200:
                    logger.info(f"Successfully sent payload {idx}/{len(payloads)}: {payload['alert_name']}")
                else:
                    logger.error(f"Failed to send payload {idx}/{len(payloads)}: {response.status_code} - {response.text}")
            
            except requests.exceptions.ConnectionError:
                logger.error(f"Connection error sending payload {idx}/{len(payloads)}: webhook server unavailable")
                break
            except Exception as e:
                logger.error(f"Error sending payload {idx}/{len(payloads)}: {e}")
        
        logger.info(f"Scenario execution completed: {len(payloads)} payloads processed")
        
    except Exception as e:
        logger.error(f"Background scenario execution failed: {e}")


def convert_payload_to_webhook_format(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Convert scenario payload to webhook format expected by server."""
    source = payload["source"]
    
    # Map source to log key
    log_key_map = {
        "CODE": "app_code_diff",
        "DATABASE": "db",
        "NETWORK": "network"
    }
    
    # Build logs dict - only populate relevant domain
    logs_dict = {
        "db": "",
        "network": "",
        "app_code_diff": ""
    }
    logs_dict[log_key_map[source]] = payload["logs"]
    
    return {
        "alert_name": payload["alert_name"],
        "severity": payload["severity"],
        "source": payload["source"],
        "logs": logs_dict
    }


@app.get("/api/incidents/status")
async def get_incident_status():
    """Get current incident status and statistics."""
    try:
        # Get active incidents from database
        incidents_by_category = get_active_incidents()
        
        # Convert to response format
        incidents_response = {}
        total_incidents = 0
        
        for category in ["Network", "Database", "Code"]:
            category_incidents = incidents_by_category.get(category, [])
            incidents_response[category] = [
                IncidentResponse(
                    id=str(incident.get("id", "")),  # Convert to string
                    alert_name=incident.get("alert_name", "Unknown"),
                    severity=incident.get("severity", "UNKNOWN"),
                    category=incident.get("category", category),
                    received_at=incident.get("received_at", ""),
                    logs=incident.get("logs", {})
                )
                for incident in category_incidents
            ]
            total_incidents += len(category_incidents)
        
        return StatusResponse(
            total_incidents=total_incidents,
            incidents_by_category=incidents_response,
            last_check=datetime.now().isoformat(),
            has_active_incidents=total_incidents > 0
        )
        
    except Exception as e:
        logger.error(f"Error getting incident status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/incidents/clear")
async def clear_incidents():
    """Clear all active incidents."""
    try:
        count = clear_all_incidents()
        return {
            "status": "success",
            "message": f"All incidents cleared",
            "count": count
        }
    except Exception as e:
        logger.error(f"Error clearing incidents: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/troubleshoot")
async def run_troubleshoot_analysis(request: TroubleshootRequest):
    """Run multi-agent analysis on active incidents."""
    try:
        # Use API key from request or fall back to environment variable
        api_key = request.api_key or os.getenv("GOOGLE_API_KEY", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="API key not found in request or environment variables")
        
        # Get active incidents
        incidents_by_category = get_active_incidents()
        
        # Determine which agents to run
        agents_to_call = []
        
        if request.force_all_agents:
            # Run all agents regardless of incidents
            agents_to_call = [
                ("Network Engineer", NETWORK_ROLE, "Network"),
                ("DBA", DBA_ROLE, "Database"),
                ("Code Auditor", CODE_AUDITOR_ROLE, "Code")
            ]
        else:
            # Only run agents for categories with active incidents
            if incidents_by_category.get("Network"):
                agents_to_call.append(("Network Engineer", NETWORK_ROLE, "Network"))
            if incidents_by_category.get("Database"):
                agents_to_call.append(("DBA", DBA_ROLE, "Database"))
            if incidents_by_category.get("Code"):
                agents_to_call.append(("Code Auditor", CODE_AUDITOR_ROLE, "Code"))
        
        if not agents_to_call:
            return {
                "status": "no_analysis_needed",
                "message": "No active incidents found and force_all_agents is False",
                "agent_results": [],
                "judge_verdict": None
            }
        
        # Run agent analysis in parallel
        agent_results = {}
        
        with ThreadPoolExecutor(max_workers=len(agents_to_call)) as executor:
            futures = {
                executor.submit(
                    run_category_agent_analysis,
                    api_key,
                    incidents_by_category,
                    category,
                    agent_name,
                    agent_role,
                    force_analysis=request.force_all_agents
                ): (agent_name, category)
                for agent_name, agent_role, category in agents_to_call
            }
            
            for future in futures:
                agent_name, category = futures[future]
                try:
                    result = future.result()
                    if result:
                        agent_results[agent_name] = result
                except Exception as e:
                    logger.error(f"Agent {agent_name} failed: {e}")
                    raise
        
        if not agent_results:
            raise HTTPException(
                status_code=500,
                detail="No agent results produced. Check API key validity and agent execution logs."
            )
        
        # Convert agent results to response format
        agent_responses = []
        for agent_name, analysis in agent_results.items():
            agent_responses.append(AgentAnalysisResponse(
                agent_name=analysis.agent_name,
                status=analysis.status,
                hypothesis=analysis.hypothesis,
                confidence_score=analysis.confidence_score,
                evidence_cited=analysis.evidence_cited,
                reasoning=analysis.reasoning,
                timestamp=datetime.now().isoformat()
            ))
        
        # Run judge analysis if we have agent results
        judge_verdict = None
        judge_error = None
        if agent_results:
            try:
                judge = JudgeAgent()
                agent_analyses = list(agent_results.values())
                verdict = judge.synthesize_verdict(agent_analyses)
                
                judge_verdict = JudgeVerdictResponse(
                    root_cause_headline=verdict.root_cause_headline,
                    root_cause_agent=verdict.root_cause_agent,
                    scenarios_logic=verdict.scenarios_logic,
                    remediation_plan=verdict.remediation_plan
                )
            except Exception as e:
                judge_error = str(e)
                logger.error(f"Judge analysis failed: {e}")
        
        return {
            "status": "success",
            "message": f"Analysis completed with {len(agent_results)} agents",
            "agent_results": agent_responses,
            "judge_verdict": judge_verdict,
            "judge_error": judge_error
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error running troubleshoot analysis: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def run_category_agent_analysis(
    api_key: str,
    incidents_by_category: Dict[str, list],
    category: str,
    agent_name: str,
    agent_role: str,
    force_analysis: bool = False
) -> Optional[AgentAnalysis]:
    """Run agent analysis for all incidents in a specific category."""
    incidents = incidents_by_category.get(category, []) if incidents_by_category else []
    
    # If no incidents and not forcing, return None
    if not incidents and not force_analysis:
        return None
    
    # If no incidents but force_analysis, create a placeholder context
    if not incidents and force_analysis:
        if category == "Network":
            combined_context = "No active network incidents detected. System appears healthy from network perspective."
        elif category == "Database":
            combined_context = "No active database incidents detected. Database connections and queries appear normal."
        else:  # Code
            combined_context = "No active code-related incidents detected. Application code appears stable."
    else:
        # Combine all incidents from this category into analysis context
        context_parts = []
        for idx, incident in enumerate(incidents, 1):
            alert_name = incident.get("alert_name", "Unknown")
            severity = incident.get("severity", "UNKNOWN")
            logs = incident.get("logs", {})
            
            # Each specialist only sees their domain-specific log
            if category == "Network":
                log_data = logs.get("network", "")
            elif category == "Database":
                log_data = logs.get("db", "")
            else:  # Code
                log_data = logs.get("app_code_diff", "")
            
            context_parts.append(f"=== Incident {idx}: {alert_name} (Severity: {severity}) ===\n{log_data}")
        
        combined_context = "\n\n".join(context_parts)
    
    # Initialize agent and run analysis
    agent = SpecialistAgent(agent_name, agent_role)
    
    try:
        result = agent.analyze(combined_context)
        logger.info(f"Agent {agent_name} completed analysis of {len(incidents)} {category} incident(s)")
        return result
    except Exception as e:
        logger.error(f"Agent {agent_name} failed: {e}")
        raise


# Serve React frontend
if FRONTEND_DIST_PATH.exists():
    # Mount static files
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST_PATH / "assets"), name="assets")
    
    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """Serve React frontend for all non-API routes."""
        # Serve index.html for all routes (SPA routing)
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        
        index_file = FRONTEND_DIST_PATH / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        else:
            raise HTTPException(status_code=404, detail="Frontend not built")


if __name__ == "__main__":
    import uvicorn
    from sentinel.incidents.store import ensure_db_dir
    
    ensure_db_dir()
    logger.info("Starting War Room application on http://localhost:8000")
    logger.info("Make sure to build the frontend first: cd web && npm run build")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")