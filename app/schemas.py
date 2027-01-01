from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    org_name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=EMAIL, max_length=254)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    role: Literal["manager", "staff", "viewer"]


class UserOut(ORM):
    id: int
    org_id: int
    email: str
    role: str


class Criterion(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=1000)
    max_score: int = Field(ge=1, le=100)
    weight: float = Field(default=1.0, gt=0, le=10)


class RubricCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    criteria: list[Criterion] = Field(min_length=1, max_length=30)


class RubricOut(ORM):
    id: int
    name: str
    criteria: list
    created_at: datetime


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=20000)
    task_type: Literal["text", "code"] = "text"


class TaskOut(ORM):
    id: int
    title: str
    prompt: str
    task_type: str
    created_at: datetime


class ResponseCreate(BaseModel):
    author_type: Literal["human", "llm"]
    author_label: str = Field(default="", max_length=120)
    content: str = Field(min_length=1, max_length=50000)


class ResponseOut(ORM):
    id: int
    task_id: int
    author_type: str
    author_label: str
    content: str
    created_at: datetime


class EvaluationCreate(BaseModel):
    response_id: int
    rubric_id: int


class EvaluationOut(ORM):
    id: int
    response_id: int
    rubric_id: int
    status: str
    scores: dict | None
    judge_model: str | None = None
    attempts: int = 0
    error: str | None = None
    normalized_score: float | None = None
    created_at: datetime


class HumanScoreItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    score: float = Field(ge=0)
    rationale: str = Field(default="", max_length=2000)


class HumanScoreCreate(BaseModel):
    rubric_id: int
    scores: list[HumanScoreItem] = Field(min_length=1, max_length=30)


class HumanScoreOut(ORM):
    id: int
    response_id: int
    rubric_id: int
    scorer_id: int
    scores: list
    normalized_score: float
    created_at: datetime


class CalibrationOut(BaseModel):
    rubric_id: int
    n_pairs: int
    mae: float | None
    bias: float | None
    pearson: float | None
    spearman: float | None
    within_0_1: float | None
    weighted_kappa: float | None = None
    per_criterion_mae: dict[str, float | None]
    per_criterion_kappa: dict[str, float | None] = {}


class ScorerReliability(BaseModel):
    scorer_id: int
    n_items: int
    mae_vs_consensus: float
    bias_vs_consensus: float
    flagged: bool
    reason: str | None = None


class ReliabilityOut(BaseModel):
    rubric_id: int
    n_scorers: int
    n_multi_scored: int
    alpha: float | None
    alpha_label: str
    alpha_per_criterion: dict[str, float | None]
    scorers: list[ScorerReliability]
    note: str | None = None


class DriftOut(BaseModel):
    rubric_id: int
    window: int
    status: str
    baseline_n: int
    recent_n: int
    mean_baseline: float | None
    mean_recent: float | None
    shift: float | None
    effect_size: float | None
    z: float | None
    score_drift: bool
    judge_model_changed: bool
    baseline_failure_rate: float | None
    recent_failure_rate: float | None
    alerts: list[str]


class TestCaseCreate(BaseModel):
    __test__ = False
    name: str = Field(default="", max_length=80)
    stdin: str = Field(default="", max_length=10000)
    expected_stdout: str = Field(max_length=10000)


class TestCaseOut(ORM):
    __test__ = False
    id: int
    task_id: int
    name: str
    stdin: str
    expected_stdout: str
    created_at: datetime


class CodeRunOut(ORM):
    id: int
    response_id: int
    status: str
    passed: int | None
    total: int | None
    score: float | None
    results: list | None
    error: str | None
    created_at: datetime


class Signal(BaseModel):
    name: str
    detail: str


class DuplicatePair(BaseModel):
    response_a: int
    response_b: int
    similarity: float
    exact: bool
    author_a: str
    author_b: str


class AIFlag(BaseModel):
    response_id: int
    label: str
    score: float
    signals: list[Signal]


class FairnessGroup(BaseModel):
    group: str
    n: int
    flag_rate: float
    ratio_to_overall: float | None
    warning: bool


class FairnessOut(BaseModel):
    overall_flag_rate: float | None
    groups: list[FairnessGroup]
    note: str | None = None


class IntegrityOut(BaseModel):
    task_id: int
    kind: str
    n_responses: int
    truncated: bool
    threshold: float
    duplicate_pairs: list[DuplicatePair]
    n_ai_analyzed: int
    ai_flags: list[AIFlag]
    fairness: FairnessOut | None
    notes: list[str]


class ScorerIntegrity(BaseModel):
    scorer_id: int
    n: int
    status: str
    signals: list[Signal]


class ScorerIntegrityOut(BaseModel):
    rubric_id: int
    scorers: list[ScorerIntegrity]
    note: str


class LlmCallOut(ORM):
    id: int
    evaluation_id: int
    attempt: int
    model: str
    latency_ms: int
    prompt_tokens: int | None
    completion_tokens: int | None
    cost_usd: float | None
    status: str
    error: str | None
    created_at: datetime


class ModelUsage(BaseModel):
    model: str
    calls: int
    success_rate: float
    avg_latency_ms: int


class DailyUsage(BaseModel):
    date: str
    calls: int
    failures: int
    avg_latency_ms: int


class UsageOut(BaseModel):
    days: int
    n_calls: int
    n_ok: int
    success_rate: float | None
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    prompt_tokens: int
    completion_tokens: int
    total_cost_usd: float | None
    cost_note: str | None
    by_model: list[ModelUsage]
    daily: list[DailyUsage]


class SummaryCounts(BaseModel):
    tasks: int
    responses: int
    rubrics: int
    human_scores: int
    evaluations: int
    code_runs: int


class RecentEvaluation(ORM):
    id: int
    status: str
    normalized_score: float | None
    judge_model: str | None
    attempts: int
    created_at: datetime


class DashboardSummaryOut(BaseModel):
    counts: SummaryCounts
    evaluations_by_status: dict[str, int]
    code_runs_by_status: dict[str, int]
    mean_normalized_score: float | None
    recent_evaluations: list[RecentEvaluation]


class MetricCI(BaseModel):
    estimate: float | None
    ci_low: float | None
    ci_high: float | None


class BandOut(BaseModel):
    band: str
    n: int
    mae: float | None
    bias: float | None


class WorstCase(BaseModel):
    response_id: int
    human: float
    judge: float
    diff: float
    excerpt: str


class BenchmarkOut(BaseModel):
    rubric_id: int
    rubric_name: str
    generated_at: str
    n_items: int
    n_scorers: int
    judge_models: list[str]
    human_alpha: float | None
    metrics: dict[str, MetricCI]
    bands: list[BandOut]
    worst_cases: list[WorstCase]
    caveats: list[str]
    method: str


class LabelCriterion(BaseModel):
    name: str
    description: str = ""
    max_score: int


class LabelItem(BaseModel):
    response_id: int
    task_id: int
    task_title: str
    task_prompt: str
    content: str


class LabelProgress(BaseModel):
    labeled: int
    total: int


class LabelQueueOut(BaseModel):
    rubric_id: int
    criteria: list[LabelCriterion]
    progress: LabelProgress
    item: LabelItem | None
