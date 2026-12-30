# Web interface

The project includes a standalone web dashboard in `app.py`.
On the server side it only uses the Python standard library, and it reads the existing ETL outputs in `output/`.

## Run the interface

```powershell
.\.venv\Scripts\python.exe app.py
```

Then open the URL shown in the terminal, for example:

```text
http://127.0.0.1:8501
```

By default, the interface reads:

- `airbnb_etl.db`
- `airbnb_summary_by_city.csv`
- `etl_report.md`

From the sidebar, the `Relancer ETL` (Re-run ETL) button runs the full pipeline
and refreshes the indicators. It may take some time if the ML model
needs to be loaded.
