# Customer Forecast Processor

A Python application that standardizes weekly and monthly forecasts, matches them against an item master, and exports the results to Excel. The demo uses three fictional customers (**Norevia**, **Veltrixa**, and **Zenturix**) and generates all sample data from scratch.

## Run the demo

From the project root, using Python 3.10 or later:

```sh
python -m pip install -r requirements.txt
python demo.py mi_demo
```

Choose a folder name that does not already exist. The demo generates input files with dates relative to the day it runs, adds fictional historical snapshots, and runs the full processing workflow without requiring email configuration. Sample files from a previous run are available in `examples/inputs/` and `examples/outputs/`.

| Input | Contents |
| --- | --- |
| `downloads/norevia_orders.csv` | Weekly orders with two pickup dates, one calculated from the delivery date |
| `downloads/veltrixa_forecast.xlsx` | Monthly demand arranged in columns |
| `downloads/zenturix_forecast.xlsx` | Weekly forecast for Brumalta and one order line without a forecast marker |
| `Maestro_Previsiones.xlsx` | Local master workbook with item mappings, current forecasts, and delivery notes |
| `Transportes y notificaciones.csv` | A fictional Norevia shipment |
| `previsiones/forecast_history.csv` | Fictional historical snapshots for T‑0, T‑4, and T‑8 comparisons |

| Output | Contents |
| --- | --- |
| `importar_erp_previsiones.xlsx` | Forecast headers and lines formatted for import into the ERP |
| `report_forecast_changes.xlsx` | Changes compared with the current forecast |
| `forecast_accuracy.xlsx` | Cumulative accuracy against T‑0 and against delivery notes for closed periods |
| `upcoming_sales.xlsx` | Upcoming deliveries, recent delivery notes, and Norevia shipments |

## Graphical interface

Copy the contents of `mi_demo/inputs/` into the local `data/` folder of a clean copy of the project and run `python main_gui.py`. Process the files in `data/downloads/` and select **Brumalta** if prompted for the Zenturix plant. The application writes the reports to `data/processed/`. The demo master workbook is a static Excel file.

To enable email, set `FORECAST_EMAIL_SENDER` and `FORECAST_GMAIL_PASSWORD`, then select recipients in the application. The command-line demo runs with email disabled.

To run the forecast rule checks, use:

```sh
python test_forecast_rules.py
```

## Local files and publishing

- The `data/` folder, Python caches, temporary Excel files, and local configuration are excluded by `.gitignore`. Files already committed remain in Git history.
- Keep any older report copies or archives of previous imports that you need for audits or historical reconstruction outside the repository.
- `backfill_history.py` is an optional utility for rebuilding snapshots from previous exports. The application and demo run independently of it. If you use it, set `--output-dir` to a separate folder to avoid overwriting your existing history.
