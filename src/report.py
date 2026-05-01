"""Markdown and CSV report generation for the Airbnb ETL pipeline.

This reporting layer materializes human-readable ETL documentation and a city
summary CSV after the load stage. Reference: Vassiliadis et al. (2009) support
traceable ETL documentation, while Munoz et al. (2009) motivate explicit
quality reporting and Chen et al. (2024) motivate reporting imputation quality.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List

import pandas as pd


def _ensure_output_dir(output_dir: str) -> Path:
    """Create the report output directory when needed.

    Reference: Vassiliadis et al. (2009) emphasize reproducible ETL artifact
    management across execution environments.
    """

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    return output_path


def _render_markdown_table(records: List[Dict[str, Any]], column_order: Iterable[str]) -> List[str]:
    """Render a list of dictionaries as a Markdown table.

    Reference: Munoz et al. (2009) motivate structured reporting of ETL quality
    and control metrics for auditability.
    """

    headers = list(column_order)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for record in records:
        row = [str(record.get(header, "")) for header in headers]
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _extraction_stats(city: str, df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Build extraction metrics used in the Markdown report.

    Reference: Vassiliadis et al. (2009) model source statistics and lineage as
    core ETL metadata for operational reporting.
    """

    source_file = "generated_demo"
    if "source_file" in df.columns and not df.empty:
        source_file = str(df["source_file"].iloc[0])

    return [
        {
            "city": city,
            "rows_extracted": int(len(df)),
            "columns_selected": int(len(df.columns)),
            "missing_price_before_ml": int(df["price"].isna().sum()) if "price" in df.columns else 0,
            "source_file": source_file,
        }
    ]


def _imputation_rows(imputation_report: Dict[str, Dict[str, object]]) -> List[Dict[str, Any]]:
    """Project per-target imputation results into report rows.

    Reference: Chen et al. (2024) motivate explicit reporting of imputation
    method selection and predictive error metrics.
    """

    rows: List[Dict[str, Any]] = []
    for target, metrics in imputation_report.items():
        rows.append(
            {
                "target_column": target,
                "method": metrics["method"],
                "missing_before": metrics["missing_before"],
                "imputed_rows": metrics["imputed_rows"],
                "n_train": metrics["n_train"],
                "mae": metrics["mae"] if metrics["mae"] is not None else "n/a",
            }
        )
    return rows


def _price_traceability_rows(imputation_report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Project price-source traceability metadata into report rows."""

    warning = imputation_report.get("imputation_warning")
    return [
        {
            "price_source_distribution": imputation_report.get(
                "price_source_distribution",
                "observed=0.0%; mice_imputed=0.0%; cross_city_median=0.0%; unavailable=0.0%",
            ),
            "imputation_warning": warning if warning is not None else "",
        }
    ]


def _quality_rows(quality_result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Project quality metrics into a compact per-city report table.

    Reference: Munoz et al. (2009) discuss anomaly counts and quality scoring as
    ETL monitoring outputs.
    """

    return [
        {"metric": "rows", "value": quality_result["rows"]},
        {"metric": "anomalies", "value": quality_result["anomalies"]},
        {"metric": "quality_score", "value": quality_result["quality_score"]},
        {"metric": "duplicates", "value": quality_result["duplicates"]},
        {"metric": "price_outliers", "value": quality_result["price_outliers"]},
        {"metric": "null_count", "value": sum(quality_result["nulls"].values())},
        {"metric": "negative_values", "value": sum(quality_result["negative_values"].values())},
    ]


def _load_rows(load_result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Project SQLite load results into report rows.

    Reference: Vassiliadis et al. (2009) motivate explicit target-load
    observability for ETL runtime management.
    """

    return [
        {"metric": "listings_loaded", "value": load_result["listings_loaded"]},
        {"metric": "city_summary_written", "value": load_result["city_summary_written"]},
        {"metric": "quality_log_written", "value": load_result["quality_log_written"]},
        {"metric": "imputed_count", "value": load_result["imputed_count"]},
        {"metric": "db_path", "value": load_result["db_path"]},
    ]


def generate_report(
    extracted_data: Dict[str, pd.DataFrame],
    transformed_data: Dict[str, pd.DataFrame],
    imputation_report: Dict[str, Dict[str, Dict[str, object]]],
    quality_results: Dict[str, Dict[str, object]],
    load_results: Dict[str, Any],
    output_dir: str = "output",
) -> Dict[str, str]:
    """Generate the Markdown execution report and city summary CSV.

    Reference: Vassiliadis et al. (2009), Munoz et al. (2009), and Chen et al.
    (2024) motivate traceable reporting across ETL flow, quality, and imputation.
    """

    output_path = _ensure_output_dir(output_dir)
    report_path = output_path / "etl_report.md"
    summary_csv_path = output_path / "airbnb_summary_by_city.csv"

    city_summary_df = load_results["city_summary_df"].copy()
    city_summary_df.to_csv(summary_csv_path, index=False)

    lines: List[str] = [
        "# Airbnb ETL ML Pipeline Report",
        "",
        "## References",
    ]
    lines.extend(
        _render_markdown_table(
            [
                {
                    "citation": "Chen 2024",
                    "focus": "ML-based missing-value imputation",
                    "pipeline_use": "Supports Random Forest estimation and MAE reporting.",
                },
                {
                    "citation": "Vassiliadis 2009",
                    "focus": "ETL architecture and metadata-driven orchestration",
                    "pipeline_use": "Supports the modular Extract -> Transform -> Load design.",
                },
                {
                    "citation": "Munoz 2009",
                    "focus": "ETL quality measures and control metrics",
                    "pipeline_use": "Supports null, duplicate, outlier, and validity checks.",
                },
            ],
            ("citation", "focus", "pipeline_use"),
        )
    )

    lines.extend(
        [
            "",
            "## Pipeline Flow",
            "",
            "```text",
            "data/*_listings.csv",
            "        |",
            "        v",
            "  [1] Extract",
            "        |",
            "        v",
            "  [2] Transform + ML Imputation",
            "        |",
            "        v",
            "  [3] Quality Checks",
            "        |",
            "        v",
            "  [4] Load to SQLite",
            "        |",
            "        v",
            "  [5] Markdown + CSV Report",
            "```",
            "",
            "## City Sections",
            "",
        ]
    )

    for city in sorted(transformed_data):
        lines.append(f"### {city}")
        lines.append("")
        lines.append("#### Extraction Stats")
        lines.extend(
            _render_markdown_table(
                _extraction_stats(city, extracted_data[city]),
                ("city", "rows_extracted", "columns_selected", "missing_price_before_ml", "source_file"),
            )
        )
        lines.append("")
        lines.append("#### Imputation Stats")
        lines.extend(
            _render_markdown_table(
                _imputation_rows(imputation_report[city]),
                ("target_column", "method", "missing_before", "imputed_rows", "n_train", "mae"),
            )
        )
        lines.append("")
        lines.append("#### Price Traceability")
        lines.extend(
            _render_markdown_table(
                _price_traceability_rows(imputation_report[city]),
                ("price_source_distribution", "imputation_warning"),
            )
        )
        lines.append("")
        lines.append("#### Quality Results")
        lines.extend(_render_markdown_table(_quality_rows(quality_results[city]), ("metric", "value")))
        lines.append("")
        lines.append("#### Load Summary")
        lines.extend(_render_markdown_table(_load_rows(load_results["load_summary"][city]), ("metric", "value")))
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return {"report_path": str(report_path), "summary_csv_path": str(summary_csv_path)}
