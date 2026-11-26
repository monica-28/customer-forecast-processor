from datetime import datetime
from pathlib import Path

import pandas as pd


def load_exact_master(master_path: Path | str) -> tuple[dict[tuple[str, ...], dict[str, str]], dict[tuple[str, ...], str | list[str]], pd.DataFrame]:
    """Load the forecast master and convert it into a dictionary indexed by plant + customer tag."""
    """Load the SKU cross-reference file and convert it into a dictionary indexed by customer SKU + customer tag."""
    master_path = Path(master_path)
    if not master_path.exists():
        raise FileNotFoundError(
            f"The master file was not found at '{master_path}'. Add 'Maestro_Previsiones.xlsx' to the data/ folder."
        )

    # 1. Read sheet 1 (Maestro Previsiones)
    # Read the Excel file while preserving text values as strings to avoid formatting issues.
    df_m = pd.read_excel(master_path, sheet_name="Maestro_Previsiones", dtype=str)
    dict_maestro: dict[tuple[str, ...], dict[str, str]] = {}

    for _, row in df_m.iterrows():
        # Main identifiers used to match rows with client files.
        sku_erp = str(row.get("fx_cod_art", "")).strip() if pd.notna(row.get("fx_cod_art", "")) else ""
        planta_cli = str(row.get("fx_fab_prev_id", "")).strip().upper() if pd.notna(row.get("fx_fab_prev_id", "")) else ""
        grupo_cli = str(row.get("fx_grupo_cliente", "")).strip().upper() if pd.notna(row.get("fx_grupo_cliente", "")) else ""

        if grupo_cli.upper() == "ZENTURIX":
            key = (planta_cli, grupo_cli, sku_erp)
        else:    
            key = (planta_cli, grupo_cli)

        # Normalize the forecast identifier to 6 digits.
        raw_prev = str(row.get("xprevivent_id", "")).strip().split(".")[0] if pd.notna(row.get("xprevivent_id", "")) else "0"
        prev_id_formatted = raw_prev.zfill(6)

        # Keep a valid date even if the master contains missing or malformed values.
        raw_fealta = row.get("xfealta")

        parsed_fealta = pd.to_datetime(
            raw_fealta,
            format="%d/%m/%Y",
            errors="coerce",
        )

        fealta_val = (
            parsed_fealta.strftime("%d/%m/%Y")
            if pd.notna(parsed_fealta)
            else datetime.now().strftime("%d/%m/%Y")
        )

        # Forecast year from the master or the current year if missing.
        raw_year = str(row.get("fx_year_prev", "")).strip().split(".")[0]
        year_val = raw_year if (raw_year and raw_year != "nan") else str(datetime.now().year)

        # Store fields needed for header and forecast line generation.
        dict_maestro[key] = {
            "txtempresa_id": str(row.get("xempresa_id", "DM")).strip() if pd.notna(row.get("xempresa_id", "DM")) else "DM",
            "txtprevivent_id": prev_id_formatted,
            "fx_fab_prev_id": planta_cli,
            "fx_fab_prev": str(row.get("fx_fab_prev", "")).strip() if pd.notna(row.get("fx_fab_prev", "")) else "",
            "fx_master_prev": str(row.get("fx_master_prev", "-1")).strip() if pd.notna(row.get("fx_master_prev", "-1")) else "-1",
            "fx_year_prev": year_val,
            "txtdesc_prevta": str(row.get("xdesc_prevta", "")).strip() if pd.notna(row.get("xdesc_prevta", "")) else "",
            "txtfealta": fealta_val,
            "txtobservacion": str(row.get("xobservacion", "")).strip() if pd.notna(row.get("xobservacion", "")) else "",
            "fx_cod_art": sku_erp,
            }

    # 2. Read sheet 2 (SKU Customer - ERP)
    df_art = pd.read_excel(master_path, sheet_name="Art_Cli", dtype=str)
    dict_art: dict[tuple[str, ...], str | list[str]] = {}

    for _, row in df_art.iterrows():
        SKU_cli = str(row.get("xarticulo_cliente", "")).strip() if pd.notna(row.get("xarticulo_cliente", "")) else ""
        tag_cli = str(row.get("fx_xgrupo_cli", "")).strip().upper() if pd.notna(row.get("fx_xgrupo_cli", "")) else ""
        SKU_erp = str(row.get("xarticulo_id", "")).strip().split(".")[0] if pd.notna(row.get("xarticulo_id", "")) else ""
        id_cli = str(row.get("xcliente_id", "")).strip() if pd.notna(row.get("xcliente_id", "")) else ""
        prod_plant = str(row.get("xplanta", "")).strip().upper() if pd.notna(row.get("xplanta", "")) else ""

        if tag_cli.upper() == "NOREVIA":  
            if SKU_cli and tag_cli:
                dict_art[(SKU_cli, tag_cli, prod_plant)] = [SKU_erp, id_cli]
        
        if tag_cli.upper() == "VELTRIXA":
            if SKU_cli and tag_cli:
                dict_art[(SKU_cli, tag_cli)] = [SKU_erp, id_cli]

        else:
            if SKU_cli:
                dict_art[(SKU_cli,)] = SKU_erp

    # 3. Read sheet 4 (Last Delivery Notes)
    df_last_delivery = pd.read_excel(
        master_path,
        sheet_name="Albaranes",
        dtype={
            "Albarán": str,
            "Fecha albarán": str,
            "Cliente": str,
            "Grupo cliente": str,
            "Artículo": str,
            "Cantidad albaranada": str,
            "Sección": str,
            "Plan entrega": str,
            "Pedido": str,
            "Linea pedido": str,
            "Fecha entrega pedido": str,
            "Cantidad pedido": str,
            "Cantidad servida": str,
            "Cantidad pendiente": str,
        },
    )

    # Normalizar datos y cambiar formatos
    df_last_delivery["Albarán"] = df_last_delivery["Albarán"].str.strip()
    df_last_delivery["Fecha albarán"] = pd.to_datetime(df_last_delivery["Fecha albarán"], errors="coerce", dayfirst=True)
    df_last_delivery["Cliente"] = df_last_delivery["Cliente"].str.strip()
    df_last_delivery["Grupo cliente"] = df_last_delivery["Grupo cliente"].str.strip()
    df_last_delivery["Artículo"] = df_last_delivery["Artículo"].str.strip()
    df_last_delivery["Cantidad albaranada"] = pd.to_numeric(df_last_delivery["Cantidad albaranada"], errors="coerce")
    df_last_delivery["Plan entrega"] = df_last_delivery["Plan entrega"].str.strip()
    df_last_delivery["Pedido"] = df_last_delivery["Pedido"].str.strip()
    df_last_delivery["Linea pedido"] = pd.to_numeric(df_last_delivery["Linea pedido"], errors="coerce").astype("Int64")
    df_last_delivery["Fecha entrega pedido"] = pd.to_datetime(df_last_delivery["Fecha entrega pedido"], errors="coerce", dayfirst=True)
    df_last_delivery["Cantidad pedido"] = pd.to_numeric(df_last_delivery["Cantidad pedido"], errors="coerce")
    df_last_delivery["Cantidad pendiente"] = pd.to_numeric(df_last_delivery["Cantidad pendiente"], errors="coerce")
    df_last_delivery["Cantidad servida"] = pd.to_numeric(df_last_delivery["Cantidad servida"], errors="coerce")

    return dict_maestro, dict_art, df_last_delivery
