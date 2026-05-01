# Airbnb ETL ML Pipeline Report

## References
| citation | focus | pipeline_use |
| --- | --- | --- |
| Chen 2024 | ML-based missing-value imputation | Supports Random Forest estimation and MAE reporting. |
| Vassiliadis 2009 | ETL architecture and metadata-driven orchestration | Supports the modular Extract -> Transform -> Load design. |
| Munoz 2009 | ETL quality measures and control metrics | Supports null, duplicate, outlier, and validity checks. |

## Pipeline Flow

```text
data/*_listings.csv
        |
        v
  [1] Extract
        |
        v
  [2] Transform + ML Imputation
        |
        v
  [3] Quality Checks
        |
        v
  [4] Load to SQLite
        |
        v
  [5] Markdown + CSV Report
```

## City Sections

### Amsterdam

#### Extraction Stats
| city | rows_extracted | columns_selected | missing_price_before_ml | source_file |
| --- | --- | --- | --- | --- |
| Amsterdam | 30 | 14 | 0 | amsterdam_listings.csv |

#### Imputation Stats
| target_column | method | missing_before | imputed_rows | n_train | mae |
| --- | --- | --- | --- | --- | --- |
| price | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 0 | 0 | 30 | n/a |
| reviews_per_month | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 30 | 30 | 0 | n/a |

#### Price Traceability
| price_source_distribution | imputation_warning |
| --- | --- |
| observed=100.0%; mice_imputed=0.0%; cross_city_median=0.0%; unavailable=0.0% |  |

#### Quality Results
| metric | value |
| --- | --- |
| rows | 30 |
| anomalies | 120 |
| quality_score | 0 |
| duplicates | 0 |
| price_outliers | 0 |
| null_count | 120 |
| negative_values | 0 |

#### Load Summary
| metric | value |
| --- | --- |
| listings_loaded | 30 |
| city_summary_written | 1 |
| quality_log_written | 1 |
| imputed_count | 0 |
| db_path | output\airbnb_etl.db |

### Barcelona

#### Extraction Stats
| city | rows_extracted | columns_selected | missing_price_before_ml | source_file |
| --- | --- | --- | --- | --- |
| Barcelona | 18177 | 14 | 18177 | barcelona_listings.csv |

#### Imputation Stats
| target_column | method | missing_before | imputed_rows | n_train | mae |
| --- | --- | --- | --- | --- | --- |
| price | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 18177 | 18177 | 0 | n/a |
| reviews_per_month | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 5082 | 5082 | 13095 | 0.7 |

#### Price Traceability
| price_source_distribution | imputation_warning |
| --- | --- |
| observed=0.0%; mice_imputed=0.0%; cross_city_median=100.0%; unavailable=0.0% | ATTENTION: price entierement impute depuis mediane cross-city (Amsterdam + Paris). Resultat indicatif. |

#### Quality Results
| metric | value |
| --- | --- |
| rows | 18177 |
| anomalies | 0 |
| quality_score | 100 |
| duplicates | 0 |
| price_outliers | 0 |
| null_count | 0 |
| negative_values | 0 |

#### Load Summary
| metric | value |
| --- | --- |
| listings_loaded | 18177 |
| city_summary_written | 1 |
| quality_log_written | 1 |
| imputed_count | 18177 |
| db_path | output\airbnb_etl.db |

### Paris

#### Extraction Stats
| city | rows_extracted | columns_selected | missing_price_before_ml | source_file |
| --- | --- | --- | --- | --- |
| Paris | 30 | 14 | 0 | paris_listings.csv |

#### Imputation Stats
| target_column | method | missing_before | imputed_rows | n_train | mae |
| --- | --- | --- | --- | --- | --- |
| price | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 0 | 0 | 30 | n/a |
| reviews_per_month | Semantic SBERT + PCA + MICE (IterativeImputer + RandomForest) | 30 | 30 | 0 | n/a |

#### Price Traceability
| price_source_distribution | imputation_warning |
| --- | --- |
| observed=100.0%; mice_imputed=0.0%; cross_city_median=0.0%; unavailable=0.0% |  |

#### Quality Results
| metric | value |
| --- | --- |
| rows | 30 |
| anomalies | 121 |
| quality_score | 0 |
| duplicates | 0 |
| price_outliers | 1 |
| null_count | 120 |
| negative_values | 0 |

#### Load Summary
| metric | value |
| --- | --- |
| listings_loaded | 30 |
| city_summary_written | 1 |
| quality_log_written | 1 |
| imputed_count | 0 |
| db_path | output\airbnb_etl.db |
