from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"

for path in (ROOT_DIR, SRC_DIR):
    path_str = str(path)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)

from extract import EXPECTED_COLUMNS, extract_city_frames
from load import load_to_sqlite
from main import run_pipeline
from quality import assess_quality
import transform as transform_module
from transform import transform_city_frames


def _write_listing_csv(path: Path, rows: list[dict[str, object]]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


@pytest.fixture(autouse=True)
def _fake_sentence_model(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeSentenceModel:
        def encode(
            self,
            texts: list[str],
            batch_size: int = 64,
            show_progress_bar: bool = False,
            convert_to_numpy: bool = True,
        ):
            rows = []
            for text in texts:
                value = str(text)
                rows.append(
                    [
                        float(len(value)),
                        float(sum(ord(char) for char in value) % 997),
                        float(sum(char.lower() in "aeiouy" for char in value)),
                        float(sum(char.isalpha() for char in value)),
                        float(sum(char == " " for char in value)),
                        float(sum(char.isupper() for char in value)),
                    ]
                )
            return np.asarray(rows, dtype=float)

    monkeypatch.setattr(
        transform_module,
        "_get_sentence_model",
        lambda: _FakeSentenceModel(),
    )


def _sample_transform_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id": 1,
                "name": "Central Loft",
                "host_id": 10,
                "neighbourhood": "Centrum",
                "latitude": 52.37,
                "longitude": 4.90,
                "room_type": "Entire home/apt",
                "price": 100.0,
                "minimum_nights": 2,
                "number_of_reviews": 15,
                "availability_365": 180,
                "reviews_per_month": 1.2,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
            {
                "id": 2,
                "name": "Duplicate Old",
                "host_id": 20,
                "neighbourhood": "West",
                "latitude": 52.38,
                "longitude": 4.85,
                "room_type": "Private room",
                "price": 120.0,
                "minimum_nights": 3,
                "number_of_reviews": 10,
                "availability_365": 200,
                "reviews_per_month": 0.4,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
            {
                "id": 2,
                "name": "Duplicate New",
                "host_id": 21,
                "neighbourhood": "West",
                "latitude": 52.38,
                "longitude": 4.85,
                "room_type": "Private room",
                "price": 125.0,
                "minimum_nights": 3,
                "number_of_reviews": 12,
                "availability_365": 210,
                "reviews_per_month": 0.6,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
            {
                "id": 3,
                "name": "Canal Room",
                "host_id": 30,
                "neighbourhood": "Centrum",
                "latitude": 52.36,
                "longitude": 4.89,
                "room_type": "Private room",
                "price": 90.0,
                "minimum_nights": 1,
                "number_of_reviews": 7,
                "availability_365": 220,
                "reviews_per_month": -0.5,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
            {
                "id": 4,
                "name": "Museum Flat",
                "host_id": 40,
                "neighbourhood": "Oud-West",
                "latitude": 52.35,
                "longitude": 4.87,
                "room_type": "Entire home/apt",
                "price": 200.0,
                "minimum_nights": 4,
                "number_of_reviews": 20,
                "availability_365": 140,
                "reviews_per_month": 1.5,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
            {
                "id": 5,
                "name": "Missing Price",
                "host_id": 50,
                "neighbourhood": "De Pijp",
                "latitude": 52.34,
                "longitude": 4.92,
                "room_type": "Shared room",
                "price": None,
                "minimum_nights": 2,
                "number_of_reviews": 9,
                "availability_365": 160,
                "reviews_per_month": 0.8,
                "city": "Amsterdam",
                "source_file": "amsterdam_listings.csv",
            },
        ]
    )


def _sample_csv_rows(city_label: str) -> list[dict[str, object]]:
    base_price = 110 if city_label == "Amsterdam" else 150
    return [
        {
            "id": 1,
            "name": f"{city_label} Listing 1",
            "host_id": 1001,
            "neighbourhood_cleansed": "Center",
            "latitude": 52.0,
            "longitude": 4.0,
            "room_type": "Entire home/apt",
            "price": f"${base_price}.00",
            "minimum_nights": 2,
            "reviews_count": 10,
            "availability_365": 180,
            "reviews_per_month": 1.0,
        },
        {
            "id": 2,
            "name": f"{city_label} Listing 2",
            "host_id": 1002,
            "neighbourhood_cleansed": "Center",
            "latitude": 52.1,
            "longitude": 4.1,
            "room_type": "Private room",
            "price": f"${base_price + 20}.00",
            "minimum_nights": 3,
            "reviews_count": 12,
            "availability_365": 210,
            "reviews_per_month": 0.8,
        },
        {
            "id": 3,
            "name": f"{city_label} Listing 3",
            "host_id": 1003,
            "neighbourhood_cleansed": "West",
            "latitude": 52.2,
            "longitude": 4.2,
            "room_type": "Entire home/apt",
            "price": "",
            "minimum_nights": 4,
            "reviews_count": 8,
            "availability_365": 150,
            "reviews_per_month": 1.3,
        },
    ]


def _cross_city_fallback_frames() -> dict[str, pd.DataFrame]:
    return {
        "Amsterdam": pd.DataFrame(
            [
                {
                    "id": 1,
                    "name": "Amsterdam A",
                    "host_id": 1001,
                    "neighbourhood": "Center",
                    "latitude": 52.37,
                    "longitude": 4.90,
                    "room_type": "Entire home/apt",
                    "price": 110.0,
                    "minimum_nights": 2,
                    "number_of_reviews": 18,
                    "availability_365": 120,
                    "reviews_per_month": None,
                    "city": "Amsterdam",
                    "source_file": "amsterdam_listings.csv",
                },
                {
                    "id": 2,
                    "name": "Amsterdam B",
                    "host_id": 1002,
                    "neighbourhood": "West",
                    "latitude": 52.38,
                    "longitude": 4.91,
                    "room_type": "Private room",
                    "price": 130.0,
                    "minimum_nights": 3,
                    "number_of_reviews": 10,
                    "availability_365": 180,
                    "reviews_per_month": None,
                    "city": "Amsterdam",
                    "source_file": "amsterdam_listings.csv",
                },
            ]
        ),
        "Barcelona": pd.DataFrame(
            [
                {
                    "id": 10,
                    "name": "Barcelona A",
                    "host_id": 2001,
                    "neighbourhood": "Eixample",
                    "latitude": 41.38,
                    "longitude": 2.17,
                    "room_type": "Entire home/apt",
                    "price": None,
                    "minimum_nights": 2,
                    "number_of_reviews": 25,
                    "availability_365": 200,
                    "reviews_per_month": 0.7,
                    "city": "Barcelona",
                    "source_file": "barcelona_listings.csv",
                },
                {
                    "id": 11,
                    "name": "Barcelona B",
                    "host_id": 2002,
                    "neighbourhood": "Gracia",
                    "latitude": 41.39,
                    "longitude": 2.18,
                    "room_type": "Private room",
                    "price": None,
                    "minimum_nights": 4,
                    "number_of_reviews": 12,
                    "availability_365": 150,
                    "reviews_per_month": 1.1,
                    "city": "Barcelona",
                    "source_file": "barcelona_listings.csv",
                },
            ]
        ),
        "Paris": pd.DataFrame(
            [
                {
                    "id": 20,
                    "name": "Paris A",
                    "host_id": 3001,
                    "neighbourhood": "Marais",
                    "latitude": 48.86,
                    "longitude": 2.35,
                    "room_type": "Entire home/apt",
                    "price": 150.0,
                    "minimum_nights": 2,
                    "number_of_reviews": 30,
                    "availability_365": 140,
                    "reviews_per_month": None,
                    "city": "Paris",
                    "source_file": "paris_listings.csv",
                },
                {
                    "id": 21,
                    "name": "Paris B",
                    "host_id": 3002,
                    "neighbourhood": "Montmartre",
                    "latitude": 48.87,
                    "longitude": 2.34,
                    "room_type": "Private room",
                    "price": 170.0,
                    "minimum_nights": 1,
                    "number_of_reviews": 14,
                    "availability_365": 210,
                    "reviews_per_month": None,
                    "city": "Paris",
                    "source_file": "paris_listings.csv",
                },
            ]
        ),
    }


@pytest.fixture
def transformed_data() -> dict[str, pd.DataFrame]:
    transformed, _ = transform_city_frames(_cross_city_fallback_frames())
    return transformed


@pytest.fixture
def transformed_result() -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    return transform_city_frames(_cross_city_fallback_frames())


def test_extract_city_frames_reads_matching_csvs_and_standardizes_schema(tmp_path: Path) -> None:
    _write_listing_csv(tmp_path / "amsterdam_listings.csv", _sample_csv_rows("Amsterdam"))
    _write_listing_csv(tmp_path / "paris_listings.csv", _sample_csv_rows("Paris"))
    _write_listing_csv(tmp_path / "ignored_file.csv", [{"id": 99, "price": "$999.00"}])

    extracted = extract_city_frames(data_dir=str(tmp_path))

    assert set(extracted) == {"Amsterdam", "Paris"}

    amsterdam = extracted["Amsterdam"]
    assert list(amsterdam.columns) == EXPECTED_COLUMNS + ["city", "source_file"]
    assert amsterdam.loc[0, "neighbourhood"] == "Center"
    assert amsterdam.loc[0, "number_of_reviews"] == pytest.approx(10.0)
    assert amsterdam.loc[0, "price"] == pytest.approx(110.0)
    assert amsterdam.loc[0, "city"] == "Amsterdam"
    assert amsterdam.loc[0, "source_file"] == "amsterdam_listings.csv"


def test_transform_city_frames_deduplicates_and_imputes_targets() -> None:
    transformed_data, imputation_report = transform_city_frames(
        {"Amsterdam": _sample_transform_frame()}
    )

    transformed = transformed_data["Amsterdam"].sort_values("id").reset_index(drop=True)

    assert transformed["id"].tolist() == [1, 2, 3, 4, 5]
    assert transformed["price"].notna().all()
    assert transformed["reviews_per_month"].notna().all()
    assert (transformed["reviews_per_month"] >= 0).all()
    assert bool(
        transformed.loc[transformed["id"] == 5, "price_was_imputed"].iloc[0]
    ) is True
    assert imputation_report["Amsterdam"]["price"]["imputed_rows"] == 1
    assert imputation_report["Amsterdam"]["reviews_per_month"]["imputed_rows"] == 1


def test_load_to_sqlite_replaces_existing_city_rows(tmp_path: Path) -> None:
    transformed_data, _ = transform_city_frames({"Amsterdam": _sample_transform_frame()})
    quality_results = assess_quality(transformed_data)

    load_to_sqlite(
        transformed_data=transformed_data,
        quality_results=quality_results,
        output_dir=str(tmp_path),
        db_name="test_airbnb.db",
    )

    reloaded_data = {"Amsterdam": transformed_data["Amsterdam"].head(1).copy()}
    reloaded_quality = assess_quality(reloaded_data)
    load_results = load_to_sqlite(
        transformed_data=reloaded_data,
        quality_results=reloaded_quality,
        output_dir=str(tmp_path),
        db_name="test_airbnb.db",
    )

    db_path = Path(load_results["db_path"])
    with sqlite3.connect(db_path) as conn:
        listings_count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        summary_count = conn.execute("SELECT COUNT(*) FROM city_summary").fetchone()[0]
        quality_count = conn.execute("SELECT COUNT(*) FROM quality_log").fetchone()[0]

    assert db_path.exists()
    assert listings_count == 1
    assert summary_count == 1
    assert quality_count == 1


def test_run_pipeline_end_to_end_creates_expected_outputs(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    data_dir.mkdir()

    _write_listing_csv(data_dir / "amsterdam_listings.csv", _sample_csv_rows("Amsterdam"))
    _write_listing_csv(data_dir / "paris_listings.csv", _sample_csv_rows("Paris"))

    results = run_pipeline(data_dir=str(data_dir), output_dir=str(output_dir))

    report_path = Path(results["report_path"])
    db_path = Path(results["db_path"])
    summary_path = output_dir / "airbnb_summary_by_city.csv"

    assert report_path.exists()
    assert db_path.exists()
    assert summary_path.exists()
    assert set(results["transformed_data"]) == {"Amsterdam", "Paris"}
    assert "### Amsterdam" in report_path.read_text(encoding="utf-8")


def test_barcelona_price_not_zero(transformed_data: dict[str, pd.DataFrame]) -> None:
    """Prix Barcelona ne doit jamais être 0.0 après imputation."""

    df = transformed_data["Barcelona"]
    assert df["price"].mean() > 10, (
        f"avg_price Barcelona = {df['price'].mean():.2f} - "
        "fallback cross-city n'a pas fonctionné"
    )


def test_price_source_column_exists(transformed_data: dict[str, pd.DataFrame]) -> None:
    """Colonne price_source doit exister dans chaque ville."""

    for city, df in transformed_data.items():
        assert "price_source" in df.columns, f"price_source manquant pour {city}"


def test_no_negative_prices(transformed_data: dict[str, pd.DataFrame]) -> None:
    """Aucun prix négatif après imputation."""

    for city, df in transformed_data.items():
        assert (df["price"].dropna() >= 0).all(), f"Prix négatif détecté: {city}"


def test_cross_city_fallback_metadata_present(
    transformed_result: tuple[dict[str, pd.DataFrame], dict[str, dict]]
) -> None:
    transformed_data, imputation_report = transformed_result

    assert set(transformed_data["Barcelona"]["price_source"]) == {"cross_city_median"}
    assert imputation_report["Barcelona"]["fully_missing_cols"] == ["price"]
    assert imputation_report["Barcelona"]["cross_city_fallback_used"] is True
