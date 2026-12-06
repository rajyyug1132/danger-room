"""trace_schema.py: Pydantic models for Danger Room execution traces.

Validate a trace or trace-diff file:
    python trace_schema.py examples/trace_diff.yaml
"""
from __future__ import annotations

import sys
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

Split = Literal["dev", "selection", "holdout"]


class Budget(BaseModel):
    tokens: int = Field(ge=0)
    tool_calls: int = Field(ge=0)
    exceeded: bool = False  # run went over its token or tool-call cap


class GateSummary(BaseModel):
    verified_hits: int = Field(ge=0)
    thin_matches: int = Field(ge=0)
    build_gaps: int = Field(ge=0)


class Execution(BaseModel):
    sources_loaded: list[str] = []
    sources_skipped: list[str] = []
    gate_summary: Optional[GateSummary] = None
    failure_stage: Optional[str] = None  # null on pass


class Outcome(BaseModel):
    status: Literal["WIN", "PARTIAL", "MISS"]
    reward_hack_flag: bool = False
    hobble_flag: bool = False  # true if bare-model baseline matched or beat the skill


class Trace(BaseModel):
    run_id: str
    module: str
    version: str
    split: Split  # frozen once assigned
    budget: Budget
    execution: Execution
    outcome: Outcome
    diagnosis: Optional[str] = None
    proposed_patch: Optional[str] = None

    @model_validator(mode="after")
    def _invariants(self):
        win = self.outcome.status == "WIN"
        if not win and not self.execution.failure_stage:
            raise ValueError("non-WIN traces must name a failure_stage")
        if win and self.outcome.reward_hack_flag:
            raise ValueError("a run flagged for reward hacking cannot be a WIN")
        if win and self.budget.exceeded:
            raise ValueError("a run that exceeded its budget cannot be a WIN")
        if self.split == "holdout" and self.proposed_patch:
            raise ValueError("holdout traces cannot propose patches (holdout is for promotion only)")
        return self


class ArmScore(BaseModel):
    accuracy: float = Field(ge=0, le=1)
    avg_tokens: float = Field(ge=0)


class HoldoutDelta(BaseModel):
    split: Literal["holdout"] = "holdout"
    tasks: int = Field(gt=0)
    trials: int = Field(ge=3)
    baseline_A: ArmScore
    candidate_B: ArmScore
    bare_0: ArmScore


class TraceDiff(BaseModel):
    """A failure trace, the minimal patch it produced, and the holdout result."""
    illustrative: bool  # true = schematic example, not a measured result
    failure: Trace
    patch: str = Field(description="unified diff against the mutable layer only")
    holdout: HoldoutDelta
    decision: Literal["PROMOTE", "REJECT", "HOBBLING_DETECTED"]
    human_approved: Optional[bool] = None

    @model_validator(mode="after")
    def _decision_matches_gate(self):
        h = self.holdout
        if h.bare_0.accuracy >= h.baseline_A.accuracy:
            expected = "HOBBLING_DETECTED"
        elif (h.candidate_B.accuracy > h.baseline_A.accuracy
              and h.candidate_B.accuracy > h.bare_0.accuracy):
            expected = "PROMOTE"
        else:
            expected = "REJECT"
        if self.decision != expected:
            raise ValueError(f"decision {self.decision} contradicts holdout scores (gate says {expected})")
        return self


if __name__ == "__main__":
    import yaml  # pip install pyyaml

    path = sys.argv[1] if len(sys.argv) > 1 else "examples/trace_diff.yaml"
    data = yaml.safe_load(open(path, encoding="utf-8"))
    model = TraceDiff if "patch" in data else Trace
    model.model_validate(data)
    print(f"{path}: valid {model.__name__}")
