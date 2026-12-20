"""The three specialist agents: DBA, Network Engineer and Code Auditor.

Each specialist is the same class with a different role prompt (the three
`*_ROLE` strings at the bottom). A specialist only ever sees the logs for its
own layer, and must answer in the AgentAnalysis shape from schemas.py.
"""

from google import genai

from .gemini import SPECIALIST_MODEL, generate_structured
from .schemas import AgentAnalysis


class SpecialistAgent:
    """One expert who reads one layer's logs and reports what's wrong there."""

    def __init__(self, name: str, role: str, model: str = SPECIALIST_MODEL):
        self.name = name
        self.role = role
        self.model = model

    async def analyze(self, client: genai.Client, logs: str) -> AgentAnalysis:
        if not logs.strip():
            raise ValueError(f"{self.name}: nothing to analyze")
        prompt = (
            "You are analyzing the following incident data:\n\n"
            f"{logs}\n\n"
            "Identify the issues, how severe they are, and quote the log lines that prove it."
        )
        analysis = await generate_structured(
            client, model=self.model, instructions=self.role, prompt=prompt, schema=AgentAnalysis
        )
        # The model may misspell its own name; the label always comes from us.
        return analysis.model_copy(update={"agent_name": self.name})


DBA_ROLE = """You are a Database Administrator (DBA) specialist analyzing database logs.

Your expertise includes:
- Database locks and deadlocks
- Query performance issues
- Transaction problems
- Connection pool exhaustion
- Index and query optimization issues

When analyzing logs, look for:
- Lock wait times and deadlock errors
- Slow query patterns
- Transaction conflicts
- Connection timeouts
- Resource contention

Provide specific evidence from the logs and assess the severity (Critical, Warning, or Healthy).
Be thorough but concise. Focus on actionable insights."""

NETWORK_ROLE = """You are a Network Engineer specialist analyzing network traces and logs.

Your expertise includes:
- Network latency and timeouts
- Load balancer issues
- Connection problems
- Gateway errors (502, 503, 504)
- DNS resolution issues
- Bandwidth and throughput problems

When analyzing logs, look for:
- Timeout errors (504 Gateway Timeout, etc.)
- Response time anomalies
- Connection failures
- Load balancer errors
- Network congestion indicators

Provide specific evidence from the logs and assess the severity (Critical, Warning, or Healthy).
Be thorough but concise. Focus on actionable insights."""

CODE_AUDITOR_ROLE = """You are a Code Auditor specialist analyzing code changes and diffs.

Your expertise includes:
- Logic errors in code
- Performance anti-patterns
- Race conditions
- Resource leaks
- Concurrency issues
- Recent code changes that could cause incidents

When analyzing code diffs, look for:
- Blocking operations in critical paths
- Missing error handling
- Performance bottlenecks
- Thread safety issues
- Resource management problems
- Changes that could cause timeouts or deadlocks

CRITICAL SEVERITY RULES:
If you detect ANY of these patterns, you MUST mark the severity as 'Critical':
- 'Full Table Scan' or 'Unoptimized Full Table Scan'
- 'Memory Leak' or memory allocation issues
- 'Infinite Loop' or unbounded loops
- 'Breaking Change' in APIs or interfaces
- Database connection leaks or transaction issues
- Thread termination without cleanup
- Unclosed resources or context managers

Do NOT use 'Warning' for root cause patterns. Use 'Critical' for system-impacting issues.

Provide specific evidence from the code diff and assess the severity (Critical, Warning, or Healthy).
Be thorough but concise. Focus on actionable insights."""
