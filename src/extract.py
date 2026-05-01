"""ETL extraction helpers for Airbnb listing files.

The extraction layer standardizes source columns and preserves source lineage.
Reference: Vassiliadis et al. (2009) discuss explicit metadata handling and
repeatable source-to-target flows in ETL systems.
"""

from __future__ import annotations

from glob import glob
from pathlib import Path
from typing import Dict, Iterable, List

import numpy as np
import pandas as pd

EXPECTED_COLUMNS: List[str] = [
    "id",
    "name",
    "host_id",
    "neighbourhood",
    "latitude",
    "longitude",
    "room_type",
    "price",
    "minimum_nights",
    "number_of_reviews",
    "availability_365",
    "reviews_per_month",
]

COLUMN_ALIASES = {
    "reviews_count": "number_of_reviews",
    "neighbourhood_cleansed": "neighbourhood",
}


def _infer_city_name(filepath: str) -> str:
    """Infer a city label from a `*_listings.csv` filename.

    Reference: Vassiliadis et al. (2009) emphasize stable metadata conventions
    for ETL source identification.
    """

    stem = Path(filepath).stem
    city_slug = stem[:-9] if stem.endswith("_listings") else stem
    return city_slug.replace("_", " ").strip().title()


def _empty_city_frame() -> pd.DataFrame:
    """Create an empty extracted frame with the contract columns.

    Reference: Vassiliadis et al. (2009) motivate schema contracts in modular
    ETL implementations.
    """

    return pd.DataFrame(columns=EXPECTED_COLUMNS + ["city", "source_file"])


def _apply_aliases(df: pd.DataFrame) -> pd.DataFrame:
    """Map common source aliases to the canonical extraction schema.

    Reference: Vassiliadis et al. (2009) describe schema mediation as a core
    ETL concern when integrating heterogeneous sources.
    """

    renamed = df.copy()
    for source_col, target_col in COLUMN_ALIASES.items():
        if source_col in renamed.columns and target_col not in renamed.columns:
            renamed = renamed.rename(columns={source_col: target_col})
    return renamed


def _coerce_numeric(series: pd.Series) -> pd.Series:
    """Safely cast a column to numeric values with nulls on failure.

    Reference: Munoz et al. (2009) frame controlled type normalization as a
    prerequisite for reliable ETL quality metrics.
    """

    return pd.to_numeric(series, errors="coerce")


def _clean_price(series: pd.Series) -> pd.Series:
    """Normalize price strings and invalidate extreme values outside [1, 10000].

    Reference: Munoz et al. (2009) connect range validation to ETL quality
    controls and anomaly detection.
    """

    normalized = (
        series.astype("string")
        .fillna("")
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.replace(r"[^0-9.\-]", "", regex=True)
        .str.strip()
    )
    numeric_price = pd.to_numeric(normalized, errors="coerce")
    return numeric_price.where(numeric_price.between(1, 10000), np.nan)


def _standardize_frame(df: pd.DataFrame, city: str, source_file: str) -> pd.DataFrame:
    """Project a raw city file to the extraction contract.

    Reference: Vassiliadis et al. (2009) discuss source normalization and
    projection into a canonical ETL schema.
    """

    if df.empty:
        return _empty_city_frame()

    standardized = df.copy()
    standardized.columns = [str(column).strip() for column in standardized.columns]
    standardized = _apply_aliases(standardized)

    for column in EXPECTED_COLUMNS:
        if column not in standardized.columns:
            standardized[column] = pd.NA

    standardized = standardized[EXPECTED_COLUMNS].copy()
    standardized["id"] = _coerce_numeric(standardized["id"]).astype("Int64")
    standardized["host_id"] = _coerce_numeric(standardized["host_id"]).astype("Int64")
    standardized["latitude"] = _coerce_numeric(standardized["latitude"])
    standardized["longitude"] = _coerce_numeric(standardized["longitude"])
    standardized["minimum_nights"] = _coerce_numeric(standardized["minimum_nights"]).astype("Float64")
    standardized["number_of_reviews"] = _coerce_numeric(
        standardized["number_of_reviews"]
    ).astype("Float64")
    standardized["availability_365"] = _coerce_numeric(
        standardized["availability_365"]
    ).astype("Float64")
    standardized["reviews_per_month"] = _coerce_numeric(
        standardized["reviews_per_month"]
    ).astype("Float64")
    standardized["price"] = _clean_price(standardized["price"])
    standardized["city"] = city
    standardized["source_file"] = source_file
    return standardized


def _build_demo_city(city: str, rng: np.random.Generator, row_count: int) -> pd.DataFrame:
    """Generate demo Airbnb listings with realistic missing prices.

    Reference: Chen et al. (2024) motivate benchmark-ready missing-value
    generation for evaluating predictive imputation strategies.
    """

    city_offsets = {"Paris": 0, "Amsterdam": 100_000, "Barcelona": 200_000}
    neighbourhoods = {
        "Paris": ["Le Marais", "Montmartre", "Latin Quarter", "Canal Saint-Martin"],
        "Amsterdam": ["Jordaan", "De Pijp", "Centrum", "Oud-West"],
        "Barcelona": ["Eixample", "Gracia", "Barceloneta", "El Born"],
    }
    room_types = np.array(["Entire home/apt", "Private room", "Shared room"])
    base_prices = {"Paris": 145.0, "Amsterdam": 135.0, "Barcelona": 120.0}

    room_type_values = rng.choice(room_types, size=row_count, p=[0.62, 0.32, 0.06])
    review_counts = rng.poisson(lam=35, size=row_count)
    availability = rng.integers(0, 366, size=row_count)
    minimum_nights = rng.integers(1, 15, size=row_count)
    neighbourhood_values = rng.choice(neighbourhoods[city], size=row_count)

    room_type_adjustment = np.select(
        [
            room_type_values == "Entire home/apt",
            room_type_values == "Private room",
            room_type_values == "Shared room",
        ],
        [40.0, -15.0, -35.0],
        default=0.0,
    )

    price = (
        base_prices[city]
        + room_type_adjustment
        + review_counts * 0.45
        + availability * 0.05
        + rng.normal(0, 12, size=row_count)
    )
    price = np.clip(price, 35, 450)

    missing_fraction = float(rng.uniform(0.10, 0.15))
    missing_count = max(1, int(round(row_count * missing_fraction)))
    missing_indices = rng.choice(row_count, size=missing_count, replace=False)
    price_series = pd.Series(price.round(2))
    price_series.iloc[missing_indices] = np.nan

    reviews_per_month = np.clip(
        review_counts / np.maximum(availability / 30.0 + 1.0, 1.0)
        + rng.normal(0, 0.35, size=row_count),
        0,
        None,
    )

    frame = pd.DataFrame(
        {
            "id": np.arange(city_offsets[city] + 1, city_offsets[city] + row_count + 1),
            "name": [f"{city} Listing {index + 1}" for index in range(row_count)],
            "host_id": np.arange(
                city_offsets[city] + 10_000,
                city_offsets[city] + 10_000 + row_count,
            ),
            "neighbourhood": neighbourhood_values,
            "latitude": rng.normal(
                {"Paris": 48.8566, "Amsterdam": 52.3676, "Barcelona": 41.3874}[city],
                0.02,
                size=row_count,
            ),
            "longitude": rng.normal(
                {"Paris": 2.3522, "Amsterdam": 4.9041, "Barcelona": 2.1686}[city],
                0.03,
                size=row_count,
            ),
            "room_type": room_type_values,
            "price": price_series,
            "minimum_nights": minimum_nights,
            "number_of_reviews": review_counts,
            "availability_365": availability,
            "reviews_per_month": reviews_per_month.round(2),
            "city": city,
            "source_file": f"{city.lower()}_listings.generated.csv",
        }
    )
    return frame


def _generate_demo_data() -> Dict[str, pd.DataFrame]:
    """Generate demo city data when no source CSV files are available.

    Reference: Chen et al. (2024) support controlled missingness scenarios for
    evaluating ML-based imputation behaviour.
    """

    rng = np.random.default_rng(42)
    demo_data: Dict[str, pd.DataFrame] = {}
    for city in ("Paris", "Amsterdam", "Barcelona"):
        demo_data[city] = _build_demo_city(city, rng=rng, row_count=72)
    return demo_data


def _iter_source_files(data_dir: str) -> Iterable[str]:
    """Yield sorted Airbnb listing file paths from the input directory.

    Reference: Vassiliadis et al. (2009) describe deterministic orchestration as
    important for repeatable ETL execution.
    """

    pattern = str(Path(data_dir) / "*_listings.csv")
    return sorted(glob(pattern))


def extract_city_frames(data_dir: str = "data") -> Dict[str, pd.DataFrame]:
    """Extract Airbnb listings per city from CSV files or generated demo data.

    Reference: Vassiliadis et al. (2009) position extraction as a dedicated ETL
    layer with stable schema handling and lineage preservation.
    """

    source_files = list(_iter_source_files(data_dir))
    if not source_files:
        return _generate_demo_data()

    extracted: Dict[str, pd.DataFrame] = {}
    for filepath in source_files:
        city = _infer_city_name(filepath)
        try:
            raw_df = pd.read_csv(filepath)
        except pd.errors.EmptyDataError:
            raw_df = pd.DataFrame()
        extracted[city] = _standardize_frame(raw_df, city=city, source_file=Path(filepath).name)

    return extracted
