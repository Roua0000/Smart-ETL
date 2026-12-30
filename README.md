# SmartETL – Intelligent ETL Pipeline for Airbnb Data

SmartETL is a Python ETL pipeline that extracts Airbnb listings from several cities (**Paris, Amsterdam, Barcelona**), cleans and standardises them, **fills missing values with Machine Learning**, checks data quality, and loads the result into a database ready for BI analysis.

Academic project – Business Intelligence & Data Warehouse, ITBS.

## Pipeline

```
Extract  →  Transform (+ ML imputation)  →  Quality checks  →  Load (SQLite)  →  Report
```

1. **Extract** – reads every city CSV, detects the schema, applies column aliases, cleans prices and adds a city identifier for lineage.
2. **Transform** – standardises types, removes duplicates and imputes missing values:
   - categorical columns are turned into **sentence-transformer embeddings**,
   - missing numeric values (including price) are filled with **MICE** (iterative imputation with a Random Forest regressor),
   - when a column is fully missing in one city, a **cross-city median fallback** is used and flagged,
   - imputation accuracy is measured with a hold-out **MAE**.
3. **Quality** – null counts, duplicates, negative values, price statistics and **z-score outlier detection**.
4. **Load** – writes listings, city summaries and quality logs into **SQLite** (idempotent delete-and-insert per city).
5. **Report** – generates a Markdown ETL report with extraction stats, imputation traceability (observed vs imputed prices) and quality results.

## Outputs

| File | Content |
|---|---|
| `output/airbnb_etl.db` | SQLite database (listings, summaries, quality logs) |
| `output/airbnb_summary_by_city.csv` | Key indicators per city |
| `output/etl_report.md` | Full ETL report |
| `output/quality_report.txt` | Data quality report |

## Web dashboard

A lightweight dashboard (`app.py`) displays the indicators and lets you re-run the whole pipeline from the browser. See [`FRONTEND.md`](FRONTEND.md).

## Run it

```bash
pip install -r requirements.txt
python main.py          # runs the full pipeline
python app.py           # starts the dashboard (http://127.0.0.1:8501)
pytest -q               # runs the tests
```

## Project structure

```
Smart-ETL/
├── src/
│   ├── extract.py      # extraction and schema standardisation
│   ├── transform.py    # cleaning, embeddings, MICE imputation, fallbacks
│   ├── quality.py      # data quality checks
│   ├── load.py         # SQLite loading
│   └── report.py       # Markdown report
├── tests/              # end-to-end and unit tests (pytest)
├── data/               # city CSV files
├── config/             # model configuration
├── output/             # generated files
├── main.py             # pipeline orchestrator
└── app.py              # web dashboard
```

## Tech stack

Python · pandas · NumPy · scikit-learn (IterativeImputer, Random Forest) · sentence-transformers · SQLite · pytest

---
**Author:** Roua Khmakhem · [GitHub](https://github.com/Roua0000)
