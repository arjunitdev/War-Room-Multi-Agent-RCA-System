"""The two answer shapes the agents must return: AgentAnalysis and JudgeVerdict.

These classes are passed straight to Gemini as the response schema, and the
reply is validated against them. The extra checks (non-empty evidence, a
0 to 1 confidence, minimum lengths) are validators rather than JSON schema
keywords, so Gemini sees a plain schema and Pydantic still enforces the rules.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field


def _at_least(n: int):
    def check(value: str) -> str:
        if len(value.strip()) < n:
            raise ValueError(f"must be at least {n} characters")
        return value

    return AfterValidator(check)


def _non_empty(values: list[str]) -> list[str]:
    if not values:
        raise ValueError("must quote at least one log line")
    return values


def _zero_to_one(value: float) -> float:
    if not 0.0 <= value <= 1.0:
        raise ValueError("must be between 0.0 and 1.0")
    return value


class AgentAnalysis(BaseModel):
    """What one specialist reports about its own layer."""

    agent_name: str = Field(description="Name of the agent, e.g. 'DBA' or 'Network Engineer'")
    status: Literal["Critical", "Warning", "Healthy"] = Field(
        description="How bad things look in this layer"
    )
    hypothesis: Annotated[str, _at_least(10)] = Field(
        description="One sentence on the problem found"
    )
    evidence_cited: Annotated[list[str], AfterValidator(_non_empty)] = Field(
        description="Lines quoted from the logs that support the hypothesis"
    )
    confidence_score: Annotated[float, AfterValidator(_zero_to_one)] = Field(
        description="Confidence in the hypothesis, from 0.0 to 1.0"
    )
    reasoning: Annotated[str, _at_least(50)] = Field(
        description="Why the agent reached this hypothesis"
    )


class JudgeVerdict(BaseModel):
    """The Judge's final call on what started the incident."""

    root_cause_headline: Annotated[str, _at_least(20)] = Field(
        description="One sentence summary of the failure"
    )
    root_cause_agent: str = Field(
        description="The agent who found the primary failure: 'Code Auditor', 'DBA' or 'Network Engineer'"
    )
    scenarios_logic: Annotated[str, _at_least(50)] = Field(
        description="The chain: trigger, then mechanism, then symptom"
    )
    remediation_plan: Annotated[str, _at_least(30)] = Field(
        description="Specific technical steps that fix the root cause"
    )
