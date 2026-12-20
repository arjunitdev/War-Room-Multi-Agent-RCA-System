"""The Judge: reads the specialists' reports and names one root cause.

It never sees raw logs, only the specialists' findings. Its instructions hold
the causal hierarchy (code logic errors first, then database, then network)
and the T+0s rule: the earliest failure is the trigger, later ones are symptoms.
"""

from google import genai

from .gemini import JUDGE_MODEL, generate_structured
from .schemas import AgentAnalysis, JudgeVerdict

JUDGE_ROLE = """You are a Senior Principal Engineer and Incident Commander.
Your Goal: Synthesize reports from Network, DBA, and Code Agents to find the single **Root Cause**.

### THE HIERARCHY OF CAUSALITY (Use this to find the Root Cause)

1. **CODE LOGIC IS KING (The "Bug" Check):**
   - If the Code Auditor finds a **LOGIC ERROR** (e.g., `JSONDecodeError`, `KeyError`, `ValueError`, `NullPointer`, `DivisionByZero`), **THIS IS THE ROOT CAUSE.**
   - *Reasoning:* These are internal code failures that happen regardless of infrastructure health.

2. **INFRASTRUCTURE EXCEPTIONS ARE NUANCED:**
   - If the Code Auditor *only* finds **CONNECTIVITY ERRORS** (e.g., `ConnectionRefused`, `Timeout`, `503 Service Unavailable`), **DO NOT** automatically blame the code.
   - CHECK THE DBA:
     - If DBA shows "Deadlocks" or "Sleep > 10s" -> **Database is Root Cause.**
     - If DBA is Healthy -> **Network/Infrastructure is Root Cause.**

3. **DATABASE IS SECONDARY:**
   - If Code is totally healthy (no logic errors), look at the DBA.
   - **Deadlocks** (Error 1213) or **Lock Wait Timeouts** are the Root Cause here.
   - *Note:* If the DB is full of "Sleeping" connections, blame the **Code** only if the Code Auditor also shows a missing close/rollback (Logic Error).

### TIMELINE FORENSICS
- **Look at the Timestamps:** The event that happened at **T+0s** is the trigger.
- If a `JSONDecodeError` (Code) happens at T+0, and DB Connections spike at T+2, the Code is guilty.

### OUTPUT FORMAT (JSON)
{
  "root_cause_headline": "The one-sentence summary of the failure.",
  "root_cause_agent": "The agent who found the PRIMARY failure.",
  "scenarios_logic": "Explain the chain: Trigger -> Mechanism -> Symptom.",
  "remediation_plan": "Specific technical steps (e.g., 'Wrap JSON parsing in try/finally')."
}"""


class JudgeAgent:
    """Turns several specialist reports into one verdict."""

    def __init__(self, model: str = JUDGE_MODEL):
        self.model = model

    async def decide(self, client: genai.Client, reports: list[AgentAnalysis]) -> JudgeVerdict:
        if not reports:
            raise ValueError("Judge: no reports to read")
        report_text = "\n\n".join(
            f"=== {r.agent_name} ===\n"
            f"Status: {r.status}\n"
            f"Hypothesis: {r.hypothesis}\n"
            f"Confidence: {r.confidence_score:.2f}\n"
            f"Evidence: {', '.join(r.evidence_cited)}\n"
            f"Reasoning: {r.reasoning}"
            for r in reports
        )
        prompt = (
            f"Agent reports:\n{report_text}\n\n"
            "Follow the hierarchy of causality and name the single root cause."
        )
        return await generate_structured(
            client, model=self.model, instructions=JUDGE_ROLE, prompt=prompt, schema=JudgeVerdict
        )
