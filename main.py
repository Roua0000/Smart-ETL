"""Main ETL orchestrator for the Airbnb ML pipeline.

The orchestrator runs extraction, transformation, quality, loading, and
reporting in sequence. Reference: Vassiliadis et al. (2009) motivate explicit
ETL stage orchestration and operational transparency.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(ROOT_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from extract import extract_city_frames
from load import load_to_sqlite
from quality import assess_quality
from report import generate_report
from transform import transform_city_frames


def _print_step_header(step_number: int, total_steps: int, label: str) -> None:
    """Print a consistent pipeline stage header to stdout.

    Reference: Vassiliadis et al. (2009) support explicit ETL stage boundaries
    for operational observability and troubleshooting.
    """

    print()
    print(f"[{step_number}/{total_steps}] {label}")
    print("-" * 72)


def run_pipeline(data_dir: str = "data", output_dir: str = "output") -> Dict[str, Any]:
    """Run the full Extract -> Transform -> Quality -> Load -> Report flow.

    Reference: Vassiliadis et al. (2009) frame ETL as an orchestrated sequence
    of modular stages with explicit control flow and outputs.
    """

    _print_step_header(1, 5, "Extract")
    extracted_data = extract_city_frames(data_dir=data_dir)
    print(f"Cities extracted: {len(extracted_data)}")
    print(f"Rows extracted: {sum(len(df) for df in extracted_data.values())}")

    _print_step_header(2, 5, "Transform (ML Imputation)")
    transformed_data, imputation_report = transform_city_frames(extracted_data)
    for city in sorted(imputation_report):
        price_report = imputation_report[city]["price"]
        rpm_report = imputation_report[city]["reviews_per_month"]
        print(
            f"{city}: price={price_report['method']} ({price_report['imputed_rows']} rows, "
            f"MAE={price_report['mae']}), reviews_per_month={rpm_report['method']} "
            f"({rpm_report['imputed_rows']} rows, MAE={rpm_report['mae']})"
        )

    _print_step_header(3, 5, "Quality")
    quality_results = assess_quality(transformed_data)
    total_anomalies = sum(int(metrics["anomalies"]) for metrics in quality_results.values())
    print(f"Total anomalies detected: {total_anomalies}")

    _print_step_header(4, 5, "Load (SQLite)")
    load_results = load_to_sqlite(
        transformed_data=transformed_data,
        quality_results=quality_results,
        output_dir=output_dir,
    )
    print(f"SQLite database: {load_results['db_path']}")

    _print_step_header(5, 5, "Report")
    report_results = generate_report(
        extracted_data=extracted_data,
        transformed_data=transformed_data,
        imputation_report=imputation_report,
        quality_results=quality_results,
        load_results=load_results,
        output_dir=output_dir,
    )
    print(f"Markdown report: {report_results['report_path']}")
    print(f"CSV summary: {report_results['summary_csv_path']}")

    return {
        "transformed_data": transformed_data,
        "imputation_report": imputation_report,
        "quality_results": quality_results,
        "db_path": load_results["db_path"],
        "report_path": report_results["report_path"],
    }


if __name__ == "__main__":
    run_pipeline()
