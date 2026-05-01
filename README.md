# SmartETL Airbnb - Intelligent ETL Pipeline

## 📚 Academic Project Overview

**SmartETL Airbnb** is a comprehensive Business Intelligence and Data Warehouse academic project that demonstrates modern ETL (Extract-Transform-Load) principles combined with AI/ML techniques and intelligent data engineering.

### Project Focus
- **ETL Foundations**: Complete ETL pipeline architecture
- **BI & Data Warehouse**: Data warehouse preparation and dimensional modeling
- **AI/ML Integration**: Anomaly detection using statistical methods
- **Data Quality**: Multi-dimensional quality assessment frameworks
- **Modern Data Stack**: Python-based intelligent ETL

---

## 🎯 Business Use Case

**Objective**: Design an intelligent ETL pipeline that extracts Airbnb listing data from Paris and Amsterdam, applies comprehensive data quality controls, and prepares clean data ready for BI tool integration and data warehouse loading.

### Data Sources
- **Paris Airbnb**: `data/paris_airbnb.csv`
- **Amsterdam Airbnb**: `data/amsterdam_airbnb.csv`

### Key Deliverables
1. **Cleaned Dataset**: `output/airbnb_cleaned.csv`
2. **Summary Analytics**: `output/airbnb_summary_by_city.csv`
3. **Quality Report**: `output/quality_report.txt`

---

## 🏗️ ETL Pipeline Architecture

### Phase 1: EXTRACTION
**Objective**: Gather raw data from source systems with integrity

**Operations**:
- ✓ Load CSV files from multiple cities
- ✓ Preserve data integrity from sources
- ✓ Auto-detect data schema from each source
- ✓ Identify common columns for merging
- ✓ Add city identifiers for data lineage

**Output**: Raw dataframes with city identification

**Key Functions** (in `src/extract.py`):
```python
load_city_data()           # Load individual city CSV
get_common_columns()       # Identify mergeable columns
extract_pipeline()         # Orchestrate extraction phase
```

### Phase 2: TRANSFORMATION
**Objective**: Clean, standardize, and enrich data for analysis

**Operations**:
- ✓ Standardize column names and data types
- ✓ Clean price values (remove currency symbols, fix formats)
- ✓ Handle missing values (drop rows with nulls)
- ✓ Remove duplicate records
- ✓ Merge datasets from multiple cities
- ✓ Engineer analytical features
- ✓ Detect anomalies using statistical methods

**Analytical Features Created**:
- `price_category`: Budget | Standard | Premium | Luxury
- `minimum_nights_category`: ShortTerm | Flexible | Standard | LongTerm
- `is_price_anomaly`: Boolean flag for outliers (Z-score > 3σ)

**Output**: Clean, merged, enriched dataset

**Key Functions** (in `src/transform.py`):
```python
clean_price_column()              # Standardize pricing
handle_missing_values()           # Missing data strategy
remove_duplicates()               # Data deduplication
create_price_category()           # Feature engineering
create_minimum_nights_category()  # Dimension creation
detect_price_anomalies()          # AI/ML anomaly detection
transform_pipeline()              # Orchestrate transformation
```

### Phase 3: DATA QUALITY ASSESSMENT
**Objective**: Validate data quality across six dimensions

**Quality Dimensions**:
1. **Completeness**: % of non-null values per column (Target: >99%)
2. **Accuracy**: Statistical bounds and outlier detection
3. **Consistency**: Data distribution across cities
4. **Validity**: Format and domain validation
5. **Uniqueness**: Duplicate record detection
6. **Timeliness**: Data currency assessment

**Quality Score Calculation**:
```
Overall Score = (Completeness × 0.30) + (Accuracy × 0.25) + 
                (Consistency × 0.20) + (Validity × 0.15) + 
                (Uniqueness × 0.10)
```

**Output**: Quality report with metrics and insights

**Key Classes** (in `src/quality.py`):
```python
class DataQualityReport:
    check_completeness()     # Non-null assessment
    check_accuracy()         # Range and outlier checks
    check_consistency()      # Cross-city comparison
    check_validity()         # Format and domain checks
    check_uniqueness()       # Duplicate detection
    generate_summary()       # Calculate quality score
    export_report()          # Generate text report
```

### Phase 4: LOADING
**Objective**: Export validated data to warehouse-ready formats

**Operations**:
- ✓ Save cleaned main dataset as CSV
- ✓ Generate city summary statistics
- ✓ Create data warehouse fact table structure
- ✓ Prepare dimensional analysis tables
- ✓ Optimize output for BI tool integration

**Output Files**:
- `airbnb_cleaned.csv`: Main fact table with all records
- `airbnb_summary_by_city.csv`: Aggregated summary dimension
- `quality_report.txt`: Comprehensive quality assessment

**Key Functions** (in `src/load.py`):
```python
save_cleaned_data()        # Save main dataset
create_city_summary()      # Aggregate summary statistics
save_city_summary()        # Save summary to CSV
load_pipeline()            # Orchestrate loading phase
```

---

## 📊 Data Warehouse Integration

### Fact Table Structure
The output `airbnb_cleaned.csv` serves as a fact table containing:
- **Dimensions**:
  - City (Paris, Amsterdam)
  - Price Category (Budget, Standard, Premium, Luxury)
  - Minimum Nights Category (ShortTerm, Flexible, Standard, LongTerm)
  
- **Measures**:
  - Price (numeric, cleaned)
  - Minimum Nights (numeric)
  - Quality Flags (anomaly indicators)

### Slowly Changing Dimensions (SCD)
The pipeline supports future enhancement for:
- City dimension (SCD Type 2 for historical tracking)
- Listing dimension (if extended to include listing names, hosts, etc.)

### BI Tool Compatibility
Outputs are formatted for seamless integration with:
- **Power BI**: Direct CSV import, automatic type detection
- **Tableau**: Cleansed data with analytical dimensions
- **QlikView**: Well-structured fact tables ready for associative model
- **Apache Superset**: CSV format with analytical features
- **Metabase**: Quality-assured datasets

---

## 🤖 Intelligent ETL Features

### 1. Automated Schema Detection
- Automatically identifies common columns across sources
- Detects data type mismatches
- Handles schema evolution (new columns in different sources)

### 2. Statistical Anomaly Detection
**Z-Score Based Method**:
```
Z = (Price - Mean_Price) / Std_Dev_Price
Anomaly if |Z| > 3.0 (99.7% confidence)
```

This detects:
- Suspiciously high/low prices
- Data entry errors
- Unusual listing characteristics

### 3. Multi-Dimensional Quality Assessment
Unlike simple record counts, the pipeline assesses:
- Field-level completeness
- Range validity for numeric fields
- Cross-dataset consistency
- Statistical distribution patterns

### 4. Feature Engineering
Automatic creation of analytical dimensions:
- Categorical price segmentation for business analysis
- Minimum nights classification for listing type identification
- Anomaly flags for downstream quality monitoring

---

## 🚀 Getting Started

### Prerequisites
- Python 3.8 or higher
- VS Code (recommended)
- pandas and numpy libraries

### Installation

1. **Clone or extract project**:
   ```
   cd smartetl_airbnb
   ```

2. **Create Python virtual environment**:
   ```powershell
   # Windows PowerShell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   
   # Windows CMD
   python -m venv venv
   venv\Scripts\activate.bat
   
   # macOS/Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```
   pip install -r requirements.txt
   ```

### Data Preparation

1. **Create input CSV files** in the `data/` directory:
   - `data/paris_airbnb.csv`
   - `data/amsterdam_airbnb.csv`

2. **CSV Format Requirements**:
   - First row must contain column headers
   - Common columns between files:
     - `price` (required)
     - `minimum_nights` (required)
     - Other columns (flexible, will be merged from both sources)

3. **Sample CSV Format**:
   ```csv
   id,name,price,minimum_nights,bedrooms,reviews
   1,Apartment A,"$120.00",1,2,45
   2,Apartment B,"€150,00",2,1,32
   ```

### Running the Pipeline

**Execute from command line**:
```powershell
# From project root directory
cd smartetl_airbnb
python src/main.py
```

**Expected Output**:
```
╔══════════════════════════════════════════════════════════╗
║           SMARTETL AIRBNB - INTELLIGENT ETL             ║
║      Business Intelligence & Data Warehouse Prep        ║
╚══════════════════════════════════════════════════════════╝

============================================================
PRE-FLIGHT CHECK: INPUT DATA VALIDATION
============================================================

✓ PARIS: data/paris_airbnb.csv (245.30 KB)
✓ AMSTERDAM: data/amsterdam_airbnb.csv (189.45 KB)

============================================================
PHASE 1: EXTRACTION
============================================================

[... detailed extraction logs ...]

============================================================
PIPELINE EXECUTION COMPLETED SUCCESSFULLY
============================================================
```

---

## 📁 Project Structure

```
smartetl_airbnb/
├── src/
│   ├── extract.py          # Extraction phase module
│   ├── transform.py        # Transformation phase module
│   ├── quality.py          # Quality assessment module
│   ├── load.py             # Loading phase module
│   └── main.py             # Pipeline orchestrator
├── data/
│   ├── paris_airbnb.csv    # Paris input data (user provided)
│   └── amsterdam_airbnb.csv # Amsterdam input data (user provided)
├── output/
│   ├── airbnb_cleaned.csv           # Main output - cleaned dataset
│   ├── airbnb_summary_by_city.csv   # Summary analytics by city
│   └── quality_report.txt           # Detailed quality assessment
├── requirements.txt         # Python dependencies
└── README.md               # This file
```

---

## 📊 Output Files Description

### 1. `airbnb_cleaned.csv`
**Purpose**: Main fact table for Data Warehouse integration

**Columns**:
- Source columns (from both cities)
- `price`: Cleaned numeric price
- `city`: City identifier (paris, amsterdam)
- `price_category`: Budget | Standard | Premium | Luxury
- `minimum_nights_category`: ShortTerm | Flexible | Standard | LongTerm
- `is_price_anomaly`: True | False

**Size**: All records after deduplication and cleaning
**Use**: Primary dataset for BI tools, reporting, and analysis

### 2. `airbnb_summary_by_city.csv`
**Purpose**: Summary dimension for quick city-level analysis

**Columns**:
- `city`: PARIS | AMSTERDAM
- `total_listings`: Count of listings per city
- `avg_price`: Average price
- `min_price`: Minimum price
- `max_price`: Maximum price
- `price_std_dev`: Price standard deviation
- `avg_minimum_nights`: Average minimum night requirement
- `price_anomalies`: Count of price outliers
- `anomaly_percentage`: % of anomalies

**Use**: Executive summaries, dashboard aggregates, city comparisons

### 3. `quality_report.txt`
**Purpose**: Comprehensive data quality assessment

**Contents**:
- Overall quality score (0-100)
- Dimension-wise scores:
  - Completeness (/100)
  - Accuracy (/100)
  - Consistency (/100)
  - Validity (/100)
  - Uniqueness (/100)
- Detailed metrics per column
- Anomaly summary
- Recommendations

**Use**: Data governance, audit trails, quality monitoring

---

## 🎓 Learning Outcomes

This project demonstrates:

### 1. ETL Fundamentals
- ✓ Complete Extract-Transform-Load pipeline
- ✓ Data source integration
- ✓ Data warehouse data preparation
- ✓ Modular ETL architecture

### 2. Data Quality Management
- ✓ Six-dimension quality framework
- ✓ Automated quality assessment
- ✓ Data profiling techniques
- ✓ Quality reporting and documentation

### 3. Business Intelligence Concepts
- ✓ Dimensional modeling (fact tables, dimensions)
- ✓ Schema design for analytics
- ✓ Aggregation and summarization
- ✓ BI tool integration preparation

### 4. Data Engineering Best Practices
- ✓ Modular code architecture
- ✓ Error handling and logging
- ✓ Data validation and verification
- ✓ Documentation and code comments

### 5. AI/ML in Data Engineering
- ✓ Statistical anomaly detection
- ✓ Data cleaning automation
- ✓ Feature engineering
- ✓ Pattern recognition in data quality

---

## 🔧 Troubleshooting

### Issue: "File not found" error
**Solution**: Ensure CSV files are in `data/` folder with correct names:
- `paris_airbnb.csv`
- `amsterdam_airbnb.csv`

### Issue: "price column not found"
**Solution**: Verify CSV headers match expected column names. The pipeline requires:
- `price` column (can contain values like "$100", "€100", "100")
- `minimum_nights` column (numeric)

### Issue: No output files created
**Solution**: Check:
1. Output directory exists: `output/`
2. Disk space available
3. File write permissions
4. Input CSVs have data (not empty)

### Issue: Quality score is low (<80)
**Solution**:
1. Check quality_report.txt for specific issues
2. Review input data for:
   - Missing values
   - Invalid price formats
   - Duplicate records
3. Adjust cleaning strategies in transform.py if needed

---

## 📈 Performance Metrics

### Expected Performance
- **Small dataset** (< 10,000 records): < 1 second
- **Medium dataset** (10K-100K records): 1-5 seconds
- **Large dataset** (100K+ records): 5-30 seconds

### Scalability Considerations
For larger datasets (>1M records):
1. Consider chunked processing
2. Implement batch operations
3. Use SQLite/PostgreSQL instead of CSV for staging
4. Parallelize city-level processing
5. Optimize anomaly detection algorithm

---

## 🔐 Data Privacy & Security

- ✓ All processing is local (no cloud uploads)
- ✓ No personal information is logged
- ✓ Output files contain only aggregated/anonymized data
- ✓ Quality reports contain only statistical metrics

---

## 📚 References

### ETL Best Practices
- **Kimball Method**: Dimensional modeling for data warehouses
- **Inmon Method**: Normalized data warehouse architecture
- **Data Vault 2.0**: Hub-link-satellite methodology

### Data Quality Standards
- **ISO 8601**: Date/time formatting
- **ISO 19115**: Data quality dimensions
- **DAMA DMBOK**: Data Management Body of Knowledge

### Python Libraries
- **Pandas**: Data manipulation and analysis
- **NumPy**: Numerical computing

---

## 🎯 Future Enhancements

Possible extensions:
1. **Multi-source integration**: Add more cities or platforms
2. **Real-time pipeline**: Streaming data source integration
3. **Advanced ML**: Clustering, classification algorithms
4. **Data governance**: Metadata management, lineage tracking
5. **API layer**: REST API for data access
6. **Scheduling**: Apache Airflow for production orchestration
7. **Monitoring**: Real-time quality monitoring dashboard
8. **Cloud deployment**: AWS, Azure, or GCP integration

---

## 📝 Author Notes

This project is designed for:
- **Students**: Learning ETL and BI concepts
- **Data Engineers**: Reference implementation of intelligent ETL
- **Organizations**: Template for production ETL pipelines

The code emphasizes:
- **Readability**: Clear variable names and comments
- **Modular design**: Easy to extend and maintain
- **Best practices**: Industry-standard approaches
- **Documentation**: Inline comments and comprehensive README

---

## 📞 Support

For questions or issues:
1. Check the **Troubleshooting** section above
2. Review the inline code comments
3. Check quality_report.txt for data-specific issues
4. Verify input CSV format and contents

---

## 📄 License

This is an academic project for educational purposes.

---

**Last Updated**: March 2026
**Version**: 1.0.0
**Status**: Production Ready
