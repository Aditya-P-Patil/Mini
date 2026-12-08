from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AnalysisType = Literal[
    "metric_lookup",
    "financial_comparison",
    "company_comparison",
    "revenue_growth",
    "profitability",
    "financial_ratios",
    "historical_trend",
    "segment_revenue",
    "cash_flow",
    "balance_sheet",
]

CalculationName = Literal[
    "absolute_change",
    "percentage_change",
    "year_over_year_growth",
    "quarter_over_quarter_growth",
    "compound_annual_growth_rate",
    "gross_profit_margin",
    "operating_profit_margin",
    "net_profit_margin",
    "gross_margin_change",
    "operating_margin_change",
    "net_margin_change",
    "current_ratio",
    "quick_ratio",
    "cash_ratio",
    "working_capital",
    "debt_to_equity",
    "debt_to_assets",
    "equity_to_assets",
    "net_debt",
    "interest_coverage",
    "free_cash_flow",
    "free_cash_flow_margin",
    "operating_cash_flow_margin",
    "segment_revenue_contribution",
    "historical_trend",
    "company_comparison",
]


class QuestionIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal["general_research", "financial_analysis"]
    analysis_type: AnalysisType | None = None
    requested_metrics: list[str] = Field(default_factory=list, max_length=12)
    requested_periods: list[str] = Field(default_factory=list, max_length=12)
    companies: list[str] = Field(default_factory=list, max_length=8)
    segments: list[str] = Field(default_factory=list, max_length=12)
    calculation_tools: list[CalculationName] = Field(default_factory=list, max_length=8)
    clarification_needed: bool = False
    clarification: str | None = None
    general_answer: str | None = None


class ExtractedFinancialFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, max_length=160)
    ticker: str | None = Field(default=None, max_length=16)
    metric_name: str = Field(min_length=1, max_length=100)
    original_metric_label: str = Field(min_length=1, max_length=200)
    reporting_period: str = Field(min_length=1, max_length=80)
    fiscal_year: int | None = Field(default=None, ge=1900, le=2200)
    period_type: Literal[
        "annual",
        "quarterly",
        "year_to_date",
        "point_in_time",
        "other",
    ] = "other"
    period_start: str | None = None
    period_end: str | None = None
    period_duration_months: int | None = Field(default=None, ge=1, le=120)
    reported_value: str = Field(min_length=1, max_length=80)
    currency: str | None = Field(default=None, max_length=8)
    original_unit: str | None = Field(default=None, max_length=80)
    segment: str | None = Field(default=None, max_length=120)
    geographic_scope: str | None = Field(default=None, max_length=120)
    source_id: str = Field(min_length=2, max_length=12)
    supporting_evidence: str = Field(min_length=20, max_length=800)


class FinancialExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: list[ExtractedFinancialFact] = Field(default_factory=list, max_length=100)


class FinancialRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str
    ticker: str | None = None
    metric_name: str
    original_metric_label: str
    reporting_period: str
    fiscal_year: int | None = None
    period_type: Literal[
        "annual",
        "quarterly",
        "year_to_date",
        "point_in_time",
        "other",
    ]
    period_start: str | None = None
    period_end: str | None = None
    fiscal_quarter: int | None = Field(default=None, ge=1, le=4)
    period_duration_months: int | None = Field(default=None, ge=1, le=120)
    reported_value: str
    normalized_value: Decimal
    currency: str | None = None
    currency_resolution_method: str | None = None
    currency_evidence: list[dict] = Field(default_factory=list)
    original_unit: str | None = None
    scale: Decimal = Decimal("1")
    segment: str | None = None
    geographic_scope: str | None = None
    statement_type: str | None = None
    record_role: Literal[
        "primary",
        "supplementary",
        "supporting_operand",
    ] = "primary"
    document_id: int
    chunk_id: int
    page_number: int
    source_id: str
    supporting_evidence: str
    evidence_references: list[dict] = Field(default_factory=list)


class AdditionalAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: CalculationName
    metric_name: str | None = Field(default=None, max_length=100)
    company_name: str | None = Field(default=None, max_length=160)
    reporting_period: str | None = Field(default=None, max_length=80)


class AdditionalAnalysisResult(BaseModel):
    calculation: CalculationName
    status: Literal["available", "insufficient_data"] = "available"
    result: dict
    warnings: list[str] = Field(default_factory=list)
