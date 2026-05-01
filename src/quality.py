"""Quality checks for transformed Airbnb listing data.

The quality layer surfaces nulls, duplicates, negative values, and price
outliers for each city dataset. Reference: Munoz et al. (2009) discuss ETL
quality measures and Vassiliadis et al. (2009) frame quality checks as a core
transformation concern.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

NONNEGATIVE_COLUMNS = (
    "price",
    "minimum_nights",
    "number_of_reviews",
    "availability_365",
    "reviews_per_month",
)


def _null_counts(df: pd.DataFrame) -> Dict[str, int]:
    """Count null values per column for a transformed city frame.

    Reference: Munoz et al. (2009) identify completeness metrics as a central
    component of ETL quality assessment.
    """

    return {column: int(df[column].isna().sum()) for column in df.columns}


def _price_outlier_count(df: pd.DataFrame) -> int:
    """Count price outliers using a z-score threshold greater than three.

    Reference: Munoz et al. (2009) motivate anomaly-focused quality indicators
    for out-of-range numerical attributes.
    """

    if "price" not in df.columns:
        return 0

    prices = pd.to_numeric(df["price"], errors="coerce").dropna()
    if len(prices) < 2:
        return 0

    std_value = float(prices.std())
    if std_value == 0.0:
        return 0

    z_scores = np.abs((prices - float(prices.mean())) / std_value)
    return int((z_scores > 3.0).sum())


def _duplicate_count(df: pd.DataFrame) -> int:
    """Count duplicate listing identifiers inside a city dataset.

    Reference: Munoz et al. (2009) include uniqueness checks among ETL quality
    dimensions applied after transformation.
    """

    if "id" not in df.columns or df.empty:
        return 0
    return int(df.duplicated(subset=["id"]).sum())


def _negative_value_counts(df: pd.DataFrame) -> Dict[str, int]:
    """Count invalid negative values for nonnegative business measures.

    Reference: Munoz et al. (2009) connect domain-validity checks to practical
    ETL data-quality control.
    """

    negative_counts: Dict[str, int] = {}
    for column in NONNEGATIVE_COLUMNS:
        if column not in df.columns:
            continue
        series = pd.to_numeric(df[column], errors="coerce")
        negative_counts[column] = int((series < 0).sum())
    return negative_counts


def _price_stats(df: pd.DataFrame) -> Dict[str, float | None]:
    """Summarize price distribution metrics used in quality reporting.

    Reference: Munoz et al. (2009) motivate descriptive statistical controls for
    ETL monitoring and auditability.
    """

    if "price" not in df.columns:
        return {"mean": None, "median": None, "min": None, "max": None}

    prices = pd.to_numeric(df["price"], errors="coerce").dropna()
    if prices.empty:
        return {"mean": None, "median": None, "min": None, "max": None}

    return {
        "mean": round(float(prices.mean()), 2),
        "median": round(float(prices.median()), 2),
        "min": round(float(prices.min()), 2),
        "max": round(float(prices.max()), 2),
    }


def assess_quality(transformed_data: Dict[str, pd.DataFrame]) -> Dict[str, Dict[str, object]]:
    """Assess nulls, outliers, duplicates, and negative values per city.

    Reference: Munoz et al. (2009) motivate multi-metric ETL quality scoring and
    Vassiliadis et al. (2009) support explicit validation stages in ETL flows.
    """

    quality_results: Dict[str, Dict[str, object]] = {}

    for city, df in transformed_data.items():
        nulls = _null_counts(df)
        duplicates = _duplicate_count(df)
        negative_values = _negative_value_counts(df)
        price_outliers = _price_outlier_count(df)

        anomalies = sum(nulls.values()) + duplicates + price_outliers + sum(negative_values.values())
        quality_results[city] = {
            "rows": int(len(df)),
            "anomalies": int(anomalies),
            "quality_score": int(max(0, 100 - anomalies)),
            "nulls": nulls,
            "price_stats": _price_stats(df),
            "duplicates": int(duplicates),
            "negative_values": negative_values,
            "price_outliers": int(price_outliers),
        }

    return quality_results
