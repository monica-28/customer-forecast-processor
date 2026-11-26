"""Generate artificial inputs for the current date and run the forecast pipeline."""
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import pandas as pd

from app import config, pipeline
from app.forecast_history import HISTORY_COLUMNS
from app.models import FileSelection


def generate_inputs(root: Path) -> list[FileSelection]:
    """Write matching forecasts, master records, deliveries and prior snapshots."""
    inputs = root / "downloads"
    history = root / "previsiones"
    inputs.mkdir(parents=True, exist_ok=True)
    history.mkdir(parents=True, exist_ok=True)

    today = pd.Timestamp.today().normalize()
    month = today.replace(day=1)
    monday = today - pd.Timedelta(days=today.weekday())
    week = pd.Timedelta(weeks=1)
    masters, articles, baseline, deliveries, snapshots = [], [], [], [], []

    examples = [
        ("NOREVIA", "7101", "N-VALVE", "DEMO-VALVE", "SEMANAL", 160),
        ("VELTRIXA", "SIERRA", "V-GEAR", "DEMO-GEAR", "MENSUAL", 360),
        ("ZENTURIX", "BRUMALTA", "Z-SHAFT", "DEMO-SHAFT", "SEMANAL", 85),
    ]
    for index, (client, plant, sku, material, freq, quantity) in enumerate(examples, 1):
        forecast_id = f"{index:06d}"
        customer_id = f"DEMO-C{index:02d}"
        monthly = freq == "MENSUAL"
        current = month if monthly else monday
        target = month - pd.DateOffset(months=1) if monthly else monday - week
        prior_periods = (
            [target - pd.DateOffset(months=n) for n in (2, 1, 0)]
            if monthly else [target - n * week for n in (8, 4, 0)]
        )

        masters.append({
            "xempresa_id": "DM", "xprevivent_id": forecast_id,
            "fx_fab_prev": plant, "fx_fab_prev_id": plant,
            "fx_grupo_cliente": client, "fx_cod_art": material,
            "fx_year_prev": str(today.year), "xdesc_prevta": f"Forecast {client}",
        })
        articles.append({
            "xarticulo_cliente": sku, "fx_xgrupo_cli": client,
            "xarticulo_id": material, "xcliente_id": customer_id, "xplanta": plant,
        })
        baseline.append({
            "xempresa_id": "DM", "xprevivent_id": forecast_id,
            "xarticulo_id": material, "xfenecesidad_id": current,
            "xcant_prevista": quantity - 40,
        })
        deliveries.append({
            "Albarán": f"DEMO-DN{index:02d}", "Fecha albarán": (target + pd.Timedelta(days=2)).strftime("%d/%m/%Y"),
            "Cliente": customer_id, "Grupo cliente": client, "Artículo": material,
            "Cantidad albaranada": quantity - 5, "Sección": "DEMO",
            "Plan entrega": f"DEMO-PLAN{index:02d}", "Pedido": f"DEMO-PO{index:02d}",
            "Linea pedido": 1, "Fecha entrega pedido": (target + pd.Timedelta(days=2)).strftime("%d/%m/%Y"),
            "Cantidad pedido": quantity, "Cantidad servida": quantity - 5, "Cantidad pendiente": 5,
        })
        for capture, adjustment in zip(prior_periods, (20, -15, 0)):
            snapshots.append((capture, capture, "DM", client, plant, forecast_id,
                              material, freq, target, quantity + adjustment))

    with pd.ExcelWriter(root / config.MASTER_FILE.name, engine="openpyxl") as writer:
        for name, rows in [
            ("Maestro_Previsiones", masters), ("Art_Cli", articles),
            ("previvent_actual", baseline), ("Albaranes", deliveries),
        ]:
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False)
    pd.DataFrame(snapshots, columns=HISTORY_COLUMNS).to_csv(history / "forecast_history.csv", index=False)

    pickup = monday + pd.Timedelta(days=2)
    arrival = pickup + 2 * week
    norevia = inputs / "norevia_orders.csv"
    pd.DataFrame({
        "Cantidad abierta": [160, 130],
        "Fecha de recogida": [pickup.strftime("%d.%m.%Y"), ""],
        "Fecha de Entrega": [arrival.strftime("%d.%m.%Y"), (arrival + week).strftime("%d.%m.%Y")],
        "Planta": ["7101", "7101"], "Material": ["N-VALVE", "N-VALVE"],
        "Documento compras": ["DEMO-PLAN01", "DEMO-PLAN01"],
    }).to_csv(norevia, sep=";", index=False, encoding="utf-8-sig")

    veltrixa = inputs / "veltrixa_forecast.xlsx"
    next_month = month + pd.DateOffset(months=1)
    pd.DataFrame({
        "Nombre de fábrica": ["SIERRA"], "Número del material (cliente)": ["V-GEAR"],
        "Número de material (proveedor)": ["DEMO-GEAR"],
        f"{month:%b-%Y} - Cantidad de demanda total": [360],
        f"{next_month:%b-%Y} - Cantidad de demanda total": [410],
    }).to_excel(veltrixa, index=False, engine="openpyxl")

    zenturix = inputs / "zenturix_forecast.xlsx"
    pd.DataFrame({
        "Fecha de entrega": [monday, monday + week, monday + week],
        "Material": ["Z-SHAFT"] * 3, "Cantidad pendiente": [85, 94, 15],
        "Previsión": ["X", "X", None],
    }).to_excel(zenturix, index=False, engine="openpyxl", startrow=2)

    pd.DataFrame([{
        "Material": "N-VALVE", "Descripción de Material": "Valve body",
        "Cantidad de entrega": "155", "Pedido de compras": "DEMO-PO01",
        "Fecha de recogida": (pickup - week).strftime("%d.%m.%Y"),
        "Fecha de llegada": pickup.strftime("%d.%m.%Y"),
        "Número de Planta": "7101", "Planta": "7101",
        "Entrega externa": "DEMO-EXT01", "Envío": "DEMO-SHIP01",
    }]).to_csv(root / config.NOREVIA_DELIVERY_NOTES_FILE.name, sep=";", index=False, encoding="utf-8-sig")
    return [
        FileSelection(norevia, "NOREVIA"), FileSelection(veltrixa, "VELTRIXA"),
        FileSelection(zenturix, "ZENTURIX", "BRUMALTA"),
    ]


def main() -> None:
    import argparse
    from unittest.mock import patch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory for demo inputs and reports")
    args = parser.parse_args()
    if args.destination.exists():
        parser.error("Choose a destination that does not already exist.")

    with TemporaryDirectory() as temporary:
        root = Path(temporary) / "work"
        selections = generate_inputs(root)
        seed_inputs = Path(temporary) / "inputs"
        copytree(root, seed_inputs)
        processed = root / "processed"
        processed.mkdir()
        with patch.multiple(
            pipeline,
            ensure_directories=lambda: None,
            FORECAST_HISTORY_FILE=root / "previsiones" / "forecast_history.csv",
            FORECAST_ACCURACY_HISTORY_FILE=root / "previsiones" / "forecast_accuracy_history.csv",
            FORECAST_ACCURACY_FILE=processed / config.FORECAST_ACCURACY_FILE.name,
            FORECAST_REPORT_FILE=processed / config.FORECAST_REPORT_FILE.name,
            UPCOMING_SALES_FILE=processed / config.UPCOMING_SALES_FILE.name,
            NOREVIA_DELIVERY_NOTES_FILE=root / config.NOREVIA_DELIVERY_NOTES_FILE.name,
        ):
            result = pipeline.run_pipeline(
                selections, root / config.MASTER_FILE.name, processed / config.OUTPUT_FILE.name
            )
        issues = result.errors + [issue for item in result.file_results for issue in item.errors]
        if not result.success or issues or any(item.mapped_rows == 0 for item in result.file_results):
            raise SystemExit("\n".join(issues) or "Forecast processing did not complete.")
        copytree(seed_inputs, args.destination / "inputs")
        copytree(processed, args.destination / "outputs")
        print(f"{result.header_records} forecasts, {result.final_line_records} lines → {args.destination}")


if __name__ == "__main__":
    main()
