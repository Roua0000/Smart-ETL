

from __future__ import annotations

from functools import lru_cache
from typing import Dict, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestRegressor
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer
from sklearn.metrics import mean_absolute_error

EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
UNKNOWN_CATEGORY = "Unknown"
RANDOM_STATE = 42

ROOM_TYPE_COMPONENTS = 2
NEIGHBOURHOOD_COMPONENTS = 3
ROOM_TYPE_EMB_COLS = [f"room_type_emb_{idx}" for idx in range(ROOM_TYPE_COMPONENTS)]
NEIGHBOURHOOD_EMB_COLS = [
    f"neighbourhood_emb_{idx}" for idx in range(NEIGHBOURHOOD_COMPONENTS)
]

MICE_COLS = [
    "price",
    "reviews_per_month",
    "minimum_nights",
    "number_of_reviews",
    "availability_365",
    *ROOM_TYPE_EMB_COLS,
    *NEIGHBOURHOOD_EMB_COLS,
]
ML_TARGET_COLS = ["price", "reviews_per_month"]
METHOD_LABEL = "Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest)"
PRICE_SOURCE_ORDER = (
    "observed",
    "mice_imputed",
    "cross_city_median",
    "unavailable",
)


class _CityImputationReport(dict):
    """Compatibility wrapper exposing only target-level rows to report writers.

    References: van Buuren and Groothuis-Oudshoorn (2011) for stable MICE
    workflows, and Reimers and Gurevych (2019) for the embedding stage used
    ahead of multivariate imputation.
    """

    def items(self):  # type: ignore[override]
        """Iterate only over the target-level entries expected by reporting code.

        References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
        Gurevych (2019).
        """

        for key in ML_TARGET_COLS:
            if key in self:
                yield key, self[key]


def _ensure_column(
    df: pd.DataFrame, column: str, default_value: object = np.nan
) -> pd.DataFrame:
    """Ensure an expected ETL column exists before downstream processing.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    ensured = df.copy()
    if column not in ensured.columns:
        ensured[column] = default_value
    return ensured


def _normalize_category_value(value: object) -> str:
    """Normalize a categorical value to a stable non-empty text token.

    References: Reimers and Gurevych (2019) for text embedding requirements,
    van Buuren and Groothuis-Oudshoorn (2011) for consistent predictor spaces.
    """

    if pd.isna(value):
        return UNKNOWN_CATEGORY

    text_value = str(value).strip()
    return text_value if text_value else UNKNOWN_CATEGORY


def _normalized_categorical_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return a normalized string series for one categorical feature.

    References: Reimers and Gurevych (2019), van Buuren and
    Groothuis-Oudshoorn (2011).
    """

    if column not in df.columns:
        return pd.Series(UNKNOWN_CATEGORY, index=df.index, dtype="string")

    normalized = df[column].map(_normalize_category_value)
    return normalized.astype("string")


def _check_fully_missing(
    df: pd.DataFrame, col: str, threshold: float = 0.95
) -> bool:
    """Return True when a column is missing for at least ``threshold`` rows.

    This guard prevents MICE from learning a target with effectively no anchor
    values inside a city-specific dataset. References: van Buuren and
    Groothuis-Oudshoorn (2011), Reimers and Gurevych (2019).
    """

    if col not in df.columns:
        return True

    missing_rate = float(df[col].isna().mean())
    return missing_rate >= threshold


def _cross_city_fallback(
    all_raw_data: Dict[str, pd.DataFrame], col: str, exclude_city: str
) -> float | None:
    """Compute a cross-city median for one target using the raw city frames.

    The function intentionally uses the raw extracted data rather than the
    cleaned city frame so fallback anchors exploit every observed value still
    available upstream. References: van Buuren and Groothuis-Oudshoorn (2011),
    Reimers and Gurevych (2019).
    """

    values: list[float] = []
    for city, df in all_raw_data.items():
        if city == exclude_city or col not in df.columns:
            continue

        city_values = pd.to_numeric(df[col], errors="coerce").dropna()
        if not city_values.empty:
            values.extend(city_values.astype(float).tolist())

    if not values:
        return None

    return float(np.median(values))


def _fallback_reference_cities(
    all_raw_data: Dict[str, pd.DataFrame], col: str, exclude_city: str
) -> list[str]:
    """List cities contributing observed values to a cross-city fallback.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    reference_cities: list[str] = []
    for city, df in all_raw_data.items():
        if city == exclude_city or col not in df.columns:
            continue
        city_values = pd.to_numeric(df[col], errors="coerce").dropna()
        if not city_values.empty:
            reference_cities.append(city)
    return sorted(reference_cities)


@lru_cache(maxsize=1)
def _get_sentence_model():
    """Load the multilingual Sentence-BERT model once per process on CPU.

    The underlying Hugging Face cache is managed automatically by
    ``SentenceTransformer``. References: Reimers and Gurevych (2019), van
    Buuren and Groothuis-Oudshoorn (2011).
    """

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise ImportError(
            "sentence-transformers is required for semantic categorical "
            "embeddings. Install it with `pip install sentence-transformers`."
        ) from exc

    return SentenceTransformer(EMBEDDING_MODEL_NAME, device="cpu")


def _embedding_columns(column: str) -> list[str]:
    """Return the fixed PCA component names for one categorical feature.

    References: Reimers and Gurevych (2019), van Buuren and
    Groothuis-Oudshoorn (2011).
    """

    if column == "room_type":
        return ROOM_TYPE_EMB_COLS
    if column == "neighbourhood":
        return NEIGHBOURHOOD_EMB_COLS
    raise ValueError(f"Unsupported categorical column: {column}")


def _reduce_embeddings(embedding_matrix: np.ndarray, target_components: int) -> np.ndarray:
    """Reduce SBERT embeddings to a fixed low-dimensional PCA representation.

    PCA dimensionality is padded with zeros when the number of unique category
    values is too small for the requested component count. References: Reimers
    and Gurevych (2019), van Buuren and Groothuis-Oudshoorn (2011).
    """

    if embedding_matrix.size == 0:
        return np.empty((0, target_components), dtype=float)

    n_rows, n_features = embedding_matrix.shape
    effective_components = min(target_components, n_rows, n_features)
    reduced = np.zeros((n_rows, target_components), dtype=float)

    if effective_components == 0:
        return reduced

    if n_rows == 1:
        return reduced

    pca = PCA(n_components=effective_components, random_state=RANDOM_STATE)
    reduced_partial = pca.fit_transform(embedding_matrix)
    reduced[:, :effective_components] = reduced_partial
    return reduced


def _embed_one_categorical(
    df: pd.DataFrame, column: str, target_components: int
) -> pd.DataFrame:
    """Encode one categorical column with SBERT then project it with PCA.

    References: Reimers and Gurevych (2019) for multilingual semantic
    embeddings, van Buuren and Groothuis-Oudshoorn (2011) for chained
    multivariate imputation over enriched predictors.
    """

    component_names = _embedding_columns(column)
    normalized_values = _normalized_categorical_series(df, column)

    if normalized_values.empty:
        return pd.DataFrame(index=df.index, columns=component_names, dtype=float)

    unique_values = normalized_values.drop_duplicates().tolist()
    model = _get_sentence_model()
    embeddings = np.asarray(
        model.encode(
            unique_values,
            batch_size=64,
            show_progress_bar=False,
            convert_to_numpy=True,
        ),
        dtype=float,
    )
    reduced_embeddings = _reduce_embeddings(embeddings, target_components)
    embedding_map = {
        category_value: reduced_embeddings[idx]
        for idx, category_value in enumerate(unique_values)
    }

    mapped_vectors = np.vstack(normalized_values.map(embedding_map).to_list())
    return pd.DataFrame(mapped_vectors, index=df.index, columns=component_names)


def _embed_categoricals(df: pd.DataFrame) -> pd.DataFrame:
    """Add PCA-reduced semantic embedding columns for ETL categorical fields.

    References: Reimers and Gurevych (2019), van Buuren and
    Groothuis-Oudshoorn (2011).
    """

    enriched = df.copy()
    room_type_embeddings = _embed_one_categorical(
        enriched, "room_type", ROOM_TYPE_COMPONENTS
    )
    neighbourhood_embeddings = _embed_one_categorical(
        enriched, "neighbourhood", NEIGHBOURHOOD_COMPONENTS
    )

    for embedding_frame in (room_type_embeddings, neighbourhood_embeddings):
        for column in embedding_frame.columns:
            enriched[column] = embedding_frame[column].astype(float)

    return enriched


def _build_mice_imputer() -> IterativeImputer:
    """Construct the RandomForest-based chained-equation imputer.

    References: van Buuren and Groothuis-Oudshoorn (2011) for MICE, Reimers
    and Gurevych (2019) for semantic predictors entering the MICE matrix.
    """

    return IterativeImputer(
        estimator=RandomForestRegressor(
            n_estimators=50,
            max_depth=8,
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
        max_iter=20,
        random_state=RANDOM_STATE,
        min_value=0.0,
        verbose=0,
    )


def _seed_all_null_features(
    df: pd.DataFrame, columns: Sequence[str], skip_columns: Sequence[str] = ()
) -> Tuple[pd.DataFrame, list[str]]:
    """Seed fully empty MICE columns with zeros to keep the matrix estimable.

    A target or predictor with no observed values cannot be learned by MICE.
    Seeding preserves schema compatibility while leaving MAE undefined for that
    column. References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    seeded = df.copy()
    skipped = set(skip_columns)
    all_null_columns: list[str] = []
    for column in columns:
        if column in skipped:
            continue
        if column in seeded.columns and int(seeded[column].notna().sum()) == 0:
            seeded[column] = 0.0
            all_null_columns.append(column)
    return seeded, all_null_columns


def _run_mice_matrix(df: pd.DataFrame, mice_columns: Sequence[str]) -> pd.DataFrame:
    """Run IterativeImputer on the enriched numeric feature matrix.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    numeric_input = df.loc[:, list(mice_columns)].apply(pd.to_numeric, errors="coerce")
    numeric_input = numeric_input.astype(float)

    if numeric_input.empty:
        return numeric_input.copy()

    imputer = _build_mice_imputer()
    imputed_array = imputer.fit_transform(numeric_input.values)
    return pd.DataFrame(imputed_array, columns=numeric_input.columns, index=df.index)


def _evaluate_target_mae(
    mice_input: pd.DataFrame,
    mice_columns: Sequence[str],
    target_col: str,
    all_null_columns: Sequence[str],
) -> float | None:
    """Estimate holdout MAE for one imputed target via a reproducible mask.

    References: van Buuren and Groothuis-Oudshoorn (2011) for chained-equation
    validation, Reimers and Gurevych (2019) for semantic embedding predictors.
    """

    if target_col not in mice_input.columns or target_col in all_null_columns:
        return None

    complete_index = mice_input.index[mice_input[target_col].notna()]
    if len(complete_index) < 50:
        return None

    rng = np.random.default_rng(RANDOM_STATE)
    sample_size = max(1, int(np.floor(len(complete_index) * 0.10)))
    sample_index = rng.choice(complete_index.to_numpy(), size=sample_size, replace=False)

    eval_input = mice_input.copy()
    eval_input.loc[sample_index, target_col] = np.nan
    eval_seeded, _ = _seed_all_null_features(eval_input, mice_columns)
    eval_output = _run_mice_matrix(eval_seeded, mice_columns)

    original_values = pd.to_numeric(mice_input.loc[sample_index, target_col], errors="coerce")
    imputed_values = pd.to_numeric(eval_output.loc[sample_index, target_col], errors="coerce")
    valid_mask = original_values.notna() & imputed_values.notna()

    if int(valid_mask.sum()) == 0:
        return None

    mae = mean_absolute_error(original_values[valid_mask], imputed_values[valid_mask])
    return round(float(mae), 2)


def _clean_basic(df: pd.DataFrame) -> pd.DataFrame:
    """Apply ETL cleaning before semantic enrichment and MICE.

    The step removes duplicate identifiers, coerces numeric measures, and marks
    implausible price values as missing before imputation. References: van
    Buuren and Groothuis-Oudshoorn (2011), Reimers and Gurevych (2019).
    """

    cleaned = df.copy()

    if "id" in cleaned.columns:
        cleaned = cleaned.drop_duplicates(subset=["id"], keep="last")

    for column in ["minimum_nights", "number_of_reviews", "availability_365"]:
        cleaned = _ensure_column(cleaned, column)
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")
        cleaned[column] = cleaned[column].where(cleaned[column] >= 0, np.nan)

    cleaned = _ensure_column(cleaned, "price")
    cleaned["price"] = pd.to_numeric(cleaned["price"], errors="coerce")
    cleaned["price"] = cleaned["price"].where(cleaned["price"].between(1, 10000), np.nan)

    cleaned = _ensure_column(cleaned, "reviews_per_month")
    cleaned["reviews_per_month"] = pd.to_numeric(
        cleaned["reviews_per_month"], errors="coerce"
    )
    cleaned["reviews_per_month"] = cleaned["reviews_per_month"].where(
        cleaned["reviews_per_month"] >= 0, np.nan
    )

    return cleaned


def _apply_cross_city_fallbacks(
    df: pd.DataFrame,
    all_raw_data: Dict[str, pd.DataFrame],
    city: str,
    threshold: float = 0.95,
) -> Tuple[pd.DataFrame, dict[str, object]]:
    """Anchor near-empty ML target columns with cross-city medians.

    The fallback is applied before MICE so the chained equations have a
    non-degenerate target signal when a city file lacks nearly all values for a
    business measure. References: van Buuren and Groothuis-Oudshoorn (2011),
    Reimers and Gurevych (2019).
    """

    adjusted = df.copy()
    fully_missing_cols: list[str] = []
    unavailable_cols: list[str] = []
    fallback_values: dict[str, float] = {}
    reference_cities: dict[str, list[str]] = {}

    for col in ML_TARGET_COLS:
        if col not in adjusted.columns:
            continue

        if not _check_fully_missing(adjusted, col, threshold=threshold):
            continue

        fallback_val = _cross_city_fallback(all_raw_data, col, city)
        if fallback_val is not None and fallback_val > 0:
            adjusted[col] = float(fallback_val)
            adjusted[f"{col}_source"] = "cross_city_median"
            fully_missing_cols.append(col)
            fallback_values[col] = float(fallback_val)
            reference_cities[col] = _fallback_reference_cities(all_raw_data, col, city)
            print(
                f"         WARNING {city}/{col}: fully missing -> "
                f"cross-city median = {fallback_val:.2f}"
            )
        else:
            adjusted[f"{col}_source"] = "unavailable"
            unavailable_cols.append(col)
            print(
                f"         ERROR {city}/{col}: fully missing and no "
                "cross-city reference is available"
            )

    return adjusted, {
        "fully_missing_cols": fully_missing_cols,
        "cross_city_fallback_used": bool(fully_missing_cols),
        "unavailable_cols": unavailable_cols,
        "fallback_values": fallback_values,
        "reference_cities": reference_cities,
    }


def _mice_impute(
    df: pd.DataFrame, unavailable_targets: Sequence[str] = ()
) -> Tuple[pd.DataFrame, dict[str, object]]:
    """Run MICE on the semantic feature matrix and return summary metadata.

    References: van Buuren and Groothuis-Oudshoorn (2011) for MICE, Reimers
    and Gurevych (2019) for the Sentence-BERT predictors used in the matrix.
    """

    working = df.copy()
    unavailable_set = set(unavailable_targets)
    for column in MICE_COLS:
        working = _ensure_column(working, column)

    missing_before = {
        column: int(working[column].isna().sum()) if column in working.columns else 0
        for column in ML_TARGET_COLS
    }
    mice_columns = [column for column in MICE_COLS if column not in unavailable_set]
    mice_input = working.loc[:, mice_columns].apply(pd.to_numeric, errors="coerce").astype(float)

    if mice_input.empty:
        return working, {
            "missing_before": missing_before,
            "evaluation_scores": {column: None for column in ML_TARGET_COLS},
            "n_mice_cols": len(mice_columns),
            "all_null_columns": [],
        }

    seeded_input, all_null_columns = _seed_all_null_features(
        mice_input,
        mice_columns,
        skip_columns=unavailable_targets,
    )
    if bool(seeded_input.isna().any().any()):
        imputed_matrix = _run_mice_matrix(seeded_input, mice_columns)
        for column in mice_columns:
            working[column] = imputed_matrix[column]
    else:
        imputed_matrix = seeded_input
        for column in mice_columns:
            working[column] = imputed_matrix[column]

    evaluation_scores = {}
    for target_col in ML_TARGET_COLS:
        if missing_before[target_col] == 0 or target_col not in mice_columns:
            evaluation_scores[target_col] = None
            continue

        evaluation_scores[target_col] = _evaluate_target_mae(
            mice_input=mice_input,
            mice_columns=mice_columns,
            target_col=target_col,
            all_null_columns=all_null_columns,
        )

    return working, {
        "missing_before": missing_before,
        "evaluation_scores": evaluation_scores,
        "n_mice_cols": len(mice_columns),
        "all_null_columns": all_null_columns,
    }


def _drop_emb_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Remove temporary PCA embedding columns from the final business frame.

    References: Reimers and Gurevych (2019), van Buuren and
    Groothuis-Oudshoorn (2011).
    """

    drop_columns = [
        column
        for column in df.columns
        if "_emb_" in column or (column.endswith("_source") and column != "price_source")
    ]
    return df.drop(columns=drop_columns, errors="ignore")


def _price_source_distribution(df: pd.DataFrame) -> str:
    """Format the per-city distribution of observed and imputed price values.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    if "price_source" not in df.columns or df.empty:
        return "observed=0.0%; mice_imputed=0.0%; cross_city_median=0.0%; unavailable=0.0%"

    distribution = (
        df["price_source"]
        .astype("string")
        .fillna("unavailable")
        .value_counts(normalize=True)
        .mul(100.0)
    )
    parts = [
        f"{label}={float(distribution.get(label, 0.0)):.1f}%"
        for label in PRICE_SOURCE_ORDER
    ]
    return "; ".join(parts)


def _price_imputation_warning(fallback_summary: dict[str, object]) -> str | None:
    """Build a warning message when price uses a cross-city fallback anchor.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    fully_missing_cols = set(fallback_summary.get("fully_missing_cols", []))
    if "price" not in fully_missing_cols:
        return None

    reference_cities = fallback_summary.get("reference_cities", {}).get("price", [])
    if reference_cities:
        joined_cities = " + ".join(reference_cities)
        return (
            "ATTENTION: price entierement impute depuis mediane cross-city "
            f"({joined_cities}). Resultat indicatif."
        )

    return "ATTENTION: price entierement impute depuis mediane cross-city. Resultat indicatif."


def _build_price_source(
    df: pd.DataFrame,
    original_price_missing: pd.Series,
    fallback_summary: dict[str, object],
) -> pd.Series:
    """Derive the final ``price_source`` traceability label per row.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    fully_missing_cols = set(fallback_summary.get("fully_missing_cols", []))
    unavailable_cols = set(fallback_summary.get("unavailable_cols", []))

    if "price" in fully_missing_cols:
        return pd.Series("cross_city_median", index=df.index, dtype="string")

    if "price" in unavailable_cols:
        return pd.Series("unavailable", index=df.index, dtype="string")

    price_source = pd.Series(
        np.where(original_price_missing, "mice_imputed", "observed"),
        index=df.index,
        dtype="string",
    )
    unresolved_mask = original_price_missing & df["price"].isna()
    price_source.loc[unresolved_mask] = "unavailable"
    return price_source


def _build_city_report(
    city_df: pd.DataFrame,
    original_missing_before: dict[str, int],
    mice_summary: dict[str, object],
    fallback_summary: dict[str, object],
) -> _CityImputationReport:
    """Assemble a city-level imputation report compatible with existing ETL code.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    evaluation_scores = mice_summary["evaluation_scores"]
    n_mice_cols = int(mice_summary["n_mice_cols"])

    details: dict[str, dict[str, object]] = {}
    total_imputed = 0
    for target_col in ML_TARGET_COLS:
        target_missing = int(original_missing_before.get(target_col, 0))
        target_n_train = int(len(city_df) - target_missing) if target_col in city_df.columns else 0
        total_imputed += target_missing
        details[target_col] = {
            "imputed_count": target_missing,
            "missing_before": target_missing,
            "imputed_rows": target_missing,
            "method": METHOD_LABEL,
            "mae": evaluation_scores.get(target_col),
            "n_train": target_n_train,
            "n_mice_cols": n_mice_cols,
        }

    city_maes = [value for value in evaluation_scores.values() if value is not None]
    mean_city_mae = round(float(np.mean(city_maes)), 2) if city_maes else None

    return _CityImputationReport(
        {
            "imputed_count": int(total_imputed),
            "method": METHOD_LABEL,
            "mae": mean_city_mae,
            "fully_missing_cols": list(fallback_summary.get("fully_missing_cols", [])),
            "cross_city_fallback_used": bool(
                fallback_summary.get("cross_city_fallback_used", False)
            ),
            "price_source_distribution": _price_source_distribution(city_df),
            "imputation_warning": _price_imputation_warning(fallback_summary),
            "details": details,
            "price": details["price"],
            "reviews_per_month": details["reviews_per_month"],
        }
    )


def transform_with_ml(
    raw_data: Dict[str, pd.DataFrame]
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, dict]]:
    """Transform each city dataset with semantic embeddings and MICE.

    Per city, the pipeline performs basic cleaning, SBERT embeddings with PCA,
    chained-equation imputation on the enriched matrix, and final cleanup.
    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    transformed_data: Dict[str, pd.DataFrame] = {}
    imputation_report: Dict[str, dict] = {}

    for city, city_df in raw_data.items():
        df = _clean_basic(city_df)
        original_missing_before = {
            column: int(df[column].isna().sum()) if column in df.columns else int(len(df))
            for column in ML_TARGET_COLS
        }
        original_price_missing = df["price"].isna().copy()

        df = _embed_categoricals(df)
        df, fallback_summary = _apply_cross_city_fallbacks(df, raw_data, city)
        df, mice_summary = _mice_impute(
            df,
            unavailable_targets=fallback_summary.get("unavailable_cols", []),
        )
        df["price_was_imputed"] = original_price_missing.astype(bool)
        df["price_source"] = _build_price_source(df, original_price_missing, fallback_summary)
        df = _drop_emb_cols(df)

        transformed_data[city] = df
        imputation_report[city] = _build_city_report(
            df,
            original_missing_before=original_missing_before,
            mice_summary=mice_summary,
            fallback_summary=fallback_summary,
        )

    return transformed_data, imputation_report


def transform_city_frames(
    raw_data: Dict[str, pd.DataFrame]
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, dict]]:
    """Backward-compatible alias for the ETL orchestrator entry point.

    References: van Buuren and Groothuis-Oudshoorn (2011), Reimers and
    Gurevych (2019).
    """

    return transform_with_ml(raw_data)
