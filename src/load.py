"""SQLite loading utilities for the Airbnb ETL pipeline.

This module persists transformed listings, city summaries, and quality logs to
SQLite using deterministic delete-and-insert semantics. Reference:
Vassiliadis et al. (2009) discuss structured ETL loading patterns and Munoz
et al. (2009) motivate traceable quality logging.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

LISTINGS_COLUMNS: List[str] = [
    "id",
    "city",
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
    "price_was_imputed",
    "price_source",
    "source_file",
]

PRICE_SOURCE_ORDER = (
    "observed",
    "mice_imputed",
    "cross_city_median",
    "unavailable",
)


def _ensure_output_dir(output_dir: str) -> Path:
    """Create the output directory used for SQLite artifacts.

    Reference: Vassiliadis et al. (2009) emphasize deterministic ETL runtime
    environments and artifact management.
    """

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    return output_path


def _connect_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection for the ETL warehouse file.

    Reference: Vassiliadis et al. (2009) treat the load phase as a dedicated
    persistence step with explicit target-system connectivity.
    """

    return sqlite3.connect(db_path)


def _create_tables(conn: sqlite3.Connection) -> None:
    """Create the target SQLite tables when they do not yet exist.

    Reference: Vassiliadis et al. (2009) motivate explicit target schema
    definition in ETL loading workflows.
    """

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS listings (
          id INTEGER,
          city TEXT,
          name TEXT,
          host_id INTEGER,
          neighbourhood TEXT,
          latitude REAL,
          longitude REAL,
          room_type TEXT,
          price REAL,
          minimum_nights INTEGER,
          number_of_reviews INTEGER,
          availability_365 INTEGER,
          reviews_per_month REAL,
          price_was_imputed INTEGER,
          price_source TEXT,
          source_file TEXT,
          PRIMARY KEY (id, city)
        );

        CREATE TABLE IF NOT EXISTS city_summary (
          city TEXT PRIMARY KEY,
          total_listings INTEGER,
          avg_price REAL,
          median_price REAL,
          min_price REAL,
          max_price REAL,
          imputed_count INTEGER,
          price_source_distribution TEXT,
          imputation_warning TEXT
        );

        CREATE TABLE IF NOT EXISTS quality_log (
          city TEXT PRIMARY KEY,
          rows INTEGER,
          anomalies INTEGER,
          quality_score INTEGER,
          price_mean REAL,
          price_median REAL,
          null_count INTEGER
        );
        """
    )

    existing_listing_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(listings)").fetchall()
    }
    if "price_source" not in existing_listing_columns:
        conn.execute("ALTER TABLE listings ADD COLUMN price_source TEXT")

    existing_summary_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(city_summary)").fetchall()
    }
    if "price_source_distribution" not in existing_summary_columns:
        conn.execute("ALTER TABLE city_summary ADD COLUMN price_source_distribution TEXT")
    if "imputation_warning" not in existing_summary_columns:
        conn.execute("ALTER TABLE city_summary ADD COLUMN imputation_warning TEXT")


def _prepare_listings_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Align a transformed DataFrame to the SQLite `listings` schema.

    Reference: Vassiliadis et al. (2009) highlight target projection and type
    alignment as standard load-phase operations.
    """

    prepared = df.copy()
    for column in LISTINGS_COLUMNS:
        if column not in prepared.columns:
            prepared[column] = pd.NA

    prepared = prepared[LISTINGS_COLUMNS].copy()
    prepared["price_was_imputed"] = prepared["price_was_imputed"].fillna(False).astype(int)
    prepared["price_source"] = prepared["price_source"].fillna("unavailable").astype(str)
    prepared = prepared.drop_duplicates(subset=["id", "city"], keep="last")
    return prepared


def _format_price_source_distribution(df: pd.DataFrame) -> str:
    """Format the per-city price-source share for the summary output."""

    if "price_source" not in df.columns or df.empty:
        return "observed=0.0%; mice_imputed=0.0%; cross_city_median=0.0%; unavailable=0.0%"

    distribution = (
        df["price_source"]
        .astype("string")
        .fillna("unavailable")
        .value_counts(normalize=True)
        .mul(100.0)
    )
    return "; ".join(
        f"{label}={float(distribution.get(label, 0.0)):.1f}%"
        for label in PRICE_SOURCE_ORDER
    )


def _price_imputation_warning(df: pd.DataFrame) -> str | None:
    """Return a summary warning when price depends on cross-city fallback."""

    if "price_source" not in df.columns:
        return None

    price_sources = df["price_source"].astype("string").fillna("unavailable")
    if bool((price_sources == "cross_city_median").any()):
        return "ATTENTION: price entierement impute depuis mediane cross-city. Resultat indicatif."
    return None


def _delete_city_rows(conn: sqlite3.Connection, city: str) -> None:
    """Delete existing records for one city before reloading fresh rows.

    Reference: Vassiliadis et al. (2009) discuss replace-style target loading in
    controlled ETL executions.
    """

    conn.execute("DELETE FROM listings WHERE city = ?", (city,))
    conn.execute("DELETE FROM city_summary WHERE city = ?", (city,))
    conn.execute("DELETE FROM quality_log WHERE city = ?", (city,))


def _build_city_summary_df(transformed_data: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Aggregate per-city listing metrics for the summary dimension table.

    Reference: Vassiliadis et al. (2009) frame aggregation outputs as a typical
    ETL target for downstream analytical consumption.
    """

    records: List[Dict[str, Any]] = []
    for city, df in transformed_data.items():
        prices = pd.to_numeric(df.get("price"), errors="coerce").dropna()
        records.append(
            {
                "city": city,
                "total_listings": int(len(df)),
                "avg_price": round(float(prices.mean()), 2) if not prices.empty else None,
                "median_price": round(float(prices.median()), 2) if not prices.empty else None,
                "min_price": round(float(prices.min()), 2) if not prices.empty else None,
                "max_price": round(float(prices.max()), 2) if not prices.empty else None,
                "imputed_count": int(df.get("price_was_imputed", pd.Series(dtype=int)).sum()),
                "price_source_distribution": _format_price_source_distribution(df),
                "imputation_warning": _price_imputation_warning(df),
            }
        )
    return pd.DataFrame(records)


def _build_quality_log_df(quality_results: Dict[str, Dict[str, object]]) -> pd.DataFrame:
    """Project quality metrics into the SQLite `quality_log` schema.

    Reference: Munoz et al. (2009) motivate persistent ETL quality registries
    for monitoring and remediation.
    """

    records: List[Dict[str, Any]] = []
    for city, metrics in quality_results.items():
        price_stats = metrics["price_stats"]
        records.append(
            {
                "city": city,
                "rows": int(metrics["rows"]),
                "anomalies": int(metrics["anomalies"]),
                "quality_score": int(metrics["quality_score"]),
                "price_mean": price_stats["mean"],
                "price_median": price_stats["median"],
                "null_count": int(sum(metrics["nulls"].values())),
            }
        )
    return pd.DataFrame(records)


def load_to_sqlite(
    transformed_data: Dict[str, pd.DataFrame],
    quality_results: Dict[str, Dict[str, object]],
    output_dir: str = "output",
    db_name: str = "airbnb_etl.db",
) -> Dict[str, Any]:
    """Load transformed city frames and derived summaries into SQLite.

    Reference: Vassiliadis et al. (2009) model loading as the ETL stage that
    persists curated datasets into a target analytical store.
    """

    output_path = _ensure_output_dir(output_dir)
    db_path = output_path / db_name
    city_summary_df = _build_city_summary_df(transformed_data)
    quality_log_df = _build_quality_log_df(quality_results)
    load_summary: Dict[str, Dict[str, Any]] = {}

    conn = _connect_sqlite(db_path)
    try:
        _create_tables(conn)

        for city, df in transformed_data.items():
            _delete_city_rows(conn, city)

            listings_df = _prepare_listings_frame(df)
            listings_df.to_sql("listings", conn, if_exists="append", index=False)

            city_summary_df.loc[city_summary_df["city"] == city].to_sql(
                "city_summary",
                conn,
                if_exists="append",
                index=False,
            )
            quality_log_df.loc[quality_log_df["city"] == city].to_sql(
                "quality_log",
                conn,
                if_exists="append",
                index=False,
            )

            load_summary[city] = {
                "listings_loaded": int(len(listings_df)),
                "city_summary_written": 1,
                "quality_log_written": 1,
                "imputed_count": int(listings_df["price_was_imputed"].sum()),
                "db_path": str(db_path),
            }

        conn.commit()
    finally:
        conn.close()

    return {
        "db_path": str(db_path),
        "city_summary_df": city_summary_df,
        "quality_log_df": quality_log_df,
        "load_summary": load_summary,
    }
