import csv
import io
import json
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.financial_intelligence.analysis import (
    calculation_availability,
    deterministic_insights,
    run_deterministic_analysis,
)
from app.financial_intelligence.calculations import CALCULATION_SPECS
from app.financial_intelligence.schemas import (
    AdditionalAnalysisRequest,
    CalculationName,
)
from app.models import FinancialAnalysisDataset
from app.services.financial_pipeline import expand_dataset_from_documents


router = APIRouter(prefix="/financial", tags=["Financial Intelligence"])

PRESET_CALCULATIONS = {
    "revenue_growth": [
        ("year_over_year_growth", "total_revenue"),
        ("compound_annual_growth_rate", "total_revenue"),
    ],
    "profitability": [
        ("gross_profit_margin", None),
        ("operating_profit_margin", None),
        ("net_profit_margin", None),
        ("gross_margin_change", None),
        ("operating_margin_change", None),
        ("net_margin_change", None),
    ],
    "liquidity": [
        ("current_ratio", None),
        ("quick_ratio", None),
        ("cash_ratio", None),
        ("working_capital", None),
    ],
    "cash_flow": [
        ("free_cash_flow", None),
        ("free_cash_flow_margin", None),
        ("operating_cash_flow_margin", None),
    ],
    "balance_sheet": [
        ("debt_to_equity", None),
        ("debt_to_assets", None),
        ("equity_to_assets", None),
        ("net_debt", None),
        ("current_ratio", None),
    ],
}


class DatasetExpansionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: CalculationName | None = None


class PresetAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset: str = Field(min_length=1, max_length=40)


def _csv_safe_value(value):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if not isinstance(value, str):
        return value
    candidate = value.lstrip(" \t\r\n")
    if not candidate.startswith(("=", "+", "-", "@")):
        return value
    try:
        numeric_value = Decimal(value.strip())
    except InvalidOperation:
        return f"'{value}"
    if not numeric_value.is_finite():
        return f"'{value}"
    return value


def _dataset_summary(dataset: FinancialAnalysisDataset) -> dict:
    return {
        "id": dataset.id,
        "conversation_id": dataset.conversation_id,
        "title": dataset.title,
        "original_question": dataset.original_question,
        "analysis_type": dataset.analysis_type,
        "document_ids": dataset.document_ids,
        "record_count": len(dataset.extracted_records),
        "metrics": sorted(
            {
                record.get("metric_name")
                for record in dataset.extracted_records
                if record.get("metric_name")
            }
        ),
        "warnings": dataset.warnings,
        "status": (
            "partial"
            if dataset.warnings
            else "available"
        ),
        "created_at": dataset.created_at.isoformat() if dataset.created_at else None,
    }


@router.get("/datasets")
def list_financial_datasets(db: Session = Depends(get_db)):
    datasets = db.scalars(
        select(FinancialAnalysisDataset).order_by(
            FinancialAnalysisDataset.created_at.desc()
        )
    ).all()
    return [_dataset_summary(dataset) for dataset in datasets]


@router.get("/datasets/{dataset_id}")
def get_financial_dataset(dataset_id: int, db: Session = Depends(get_db)):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    return {
        **_dataset_summary(dataset),
        "extracted_records": dataset.extracted_records,
        "calculated_results": dataset.calculated_results,
        "source_references": dataset.source_references,
        "calculation_availability": calculation_availability(
            dataset.extracted_records
        ),
        "insights": deterministic_insights(dataset.extracted_records),
        "schema_version": dataset.schema_version,
    }


@router.get("/calculations")
def list_calculation_capabilities():
    return [
        {
            "calculation": calculation,
            "label": calculation.replace("_", " ").title(),
            "required_operands": spec["operands"],
            "period_requirement": spec["periods"],
            "unit": spec["unit"],
            "description": spec["description"],
        }
        for calculation, spec in CALCULATION_SPECS.items()
    ]


@router.get("/datasets/{dataset_id}/availability")
def get_dataset_calculation_availability(
    dataset_id: int,
    db: Session = Depends(get_db),
):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    return {
        "dataset_id": dataset.id,
        "calculations": calculation_availability(dataset.extracted_records),
    }


@router.get("/datasets/{dataset_id}/csv")
def download_financial_dataset_csv(
    dataset_id: int,
    db: Session = Depends(get_db),
):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    output = io.StringIO(newline="")
    columns = [
        "company_name",
        "ticker",
        "metric_name",
        "original_metric_label",
        "reporting_period",
        "fiscal_year",
        "period_type",
        "period_start",
        "period_end",
        "period_duration_months",
        "fiscal_quarter",
        "reported_value",
        "normalized_value",
        "currency",
        "currency_resolution_method",
        "currency_evidence",
        "original_unit",
        "scale",
        "statement_type",
        "record_role",
        "segment",
        "geographic_scope",
        "document_id",
        "chunk_id",
        "page_number",
        "source_id",
        "supporting_evidence",
        "evidence_references",
    ]
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for record in dataset.extracted_records:
        safe_record = {key: _csv_safe_value(value) for key, value in record.items()}
        writer.writerow(safe_record)
    filename = f"financial-analysis-{dataset.id}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/datasets/{dataset_id}/analyze")
def analyze_financial_dataset(
    dataset_id: int,
    request: AdditionalAnalysisRequest,
    db: Session = Depends(get_db),
):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    try:
        result = run_deterministic_analysis(
            dataset.extracted_records,
            request.calculation,
            metric_name=request.metric_name,
            company_name=request.company_name,
            reporting_period=request.reporting_period,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    dataset.calculated_results = [
        *dataset.calculated_results,
        result,
    ]
    dataset.warnings = list(
        dict.fromkeys([*dataset.warnings, *result["warnings"]])
    )
    db.commit()
    db.refresh(dataset)
    return result


@router.post("/datasets/{dataset_id}/expand")
def expand_financial_dataset(
    dataset_id: int,
    request: DatasetExpansionRequest,
    db: Session = Depends(get_db),
):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    result = expand_dataset_from_documents(
        db,
        dataset,
        calculation=request.calculation,
    )
    db.commit()
    db.refresh(dataset)
    return {
        **result,
        "dataset_id": dataset.id,
        "availability": calculation_availability(dataset.extracted_records),
    }


@router.post("/datasets/{dataset_id}/analyze/preset")
def analyze_financial_dataset_preset(
    dataset_id: int,
    request: PresetAnalysisRequest,
    db: Session = Depends(get_db),
):
    dataset = db.get(FinancialAnalysisDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Financial dataset not found.")
    calculations = PRESET_CALCULATIONS.get(request.preset)
    if calculations is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported analysis preset: {request.preset}",
        )
    results = [
        run_deterministic_analysis(
            dataset.extracted_records,
            calculation,
            metric_name=metric_name,
        )
        for calculation, metric_name in calculations
    ]
    for result in results:
        if result.get("status") == "available":
            dataset.calculated_results = [
                *dataset.calculated_results,
                result,
            ]
    dataset.warnings = list(
        dict.fromkeys(
            [
                *(dataset.warnings or []),
                *(
                    warning
                    for result in results
                    for warning in result.get("warnings", [])
                ),
            ]
        )
    )
    db.commit()
    db.refresh(dataset)
    return {
        "dataset_id": dataset.id,
        "preset": request.preset,
        "status": (
            "available"
            if any(result.get("status") == "available" for result in results)
            else "insufficient_data"
        ),
        "results": results,
    }
