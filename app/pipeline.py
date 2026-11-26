import shutil, os
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from app.adapters.registry import get_adapter
from app.config import FORECAST_ACCURACY_HISTORY_FILE, HISTORICAL_DIR, MASTER_FILE, OUTPUT_FILE, FORECAST_REPORT_FILE, ensure_directories, EMAIL_SENDER, FORECAST_HISTORY_FILE, FORECAST_ACCURACY_FILE, UPCOMING_SALES_FILE, NOREVIA_DELIVERY_NOTES_FILE
from app.norevia_delivery_notes import load_norevia_delivery_notes
from app.maestro import load_exact_master
from app.models import FileProcessResult, FileSelection, PipelineResult
from app.forecast_report import generate_forecast_variation_report
from app.email_sender import send_forecast_report
from app.forecast_history import save_forecast_snapshot
from app.forecast_accuracy import export_forecast_accuracy

ProgressCallback = Callable[[Path | None, str, int, int, str], None]

def notify(callback: ProgressCallback | None, path: Path | None, stage: str, current: int, total: int, message: str) -> None:
    if callback:
        callback(path, stage, current, total, message)

def add_reason(reasons: dict[str, int], reason: str, count: int = 1) -> None:
    if count > 0:
        reasons[reason] = reasons.get(reason, 0) + count

def fill_missing_dates(grouped: pd.DataFrame) -> pd.DataFrame:
    today = datetime.now()
    current_monday = pd.Timestamp(today - timedelta(days=today.weekday())).normalize()

    rows = []

    for (company, forecast, material, frequency, client), group in grouped.groupby(["empresa_id", "prevision_id", "material_erp", "tipo_frecuencia", "cliente"]):

        #if client and client.upper() == "ZENTURIX":
        #    first_current_month = pd.Timestamp(current_monday.year, current_monday.month, 1)
        #    first_monday = (first_current_month - pd.Timedelta(days=first_current_month.weekday()))
        #else:
        #    first_current_month = pd.Timestamp(today.year, today.month, 1)
        #    first_monday = current_monday
        
        first_current_month = pd.Timestamp(today.year, today.month, 1)
        first_monday = current_monday

        start_date, date_frequency = (first_current_month, "MS") if frequency == "MENSUAL" else (first_monday, "W-MON")
        end_date = min(
            group["fecha_necesidad"].max() + pd.DateOffset(months=1),
            pd.Timestamp(year=pd.Timestamp.today().year + 1, month=12, day=31)
        )
        if pd.isna(end_date) or end_date < start_date:
            end_date = start_date
        quantities = dict(zip(group["fecha_necesidad"], group["cantidad"]))
        rows.extend({
            "empresa_id": company,
            "prevision_id": forecast,
            "material_erp": material,
            "tipo_frecuencia": frequency,
            "fecha_necesidad": date,
            "cantidad": quantities.get(date, 0.0),
        } for date in pd.date_range(start_date, end_date, freq=date_frequency))

    return pd.DataFrame(rows)

def format_sheet(worksheet, dataframe: pd.DataFrame, descriptions: dict[str, str], text_columns: set[str]) -> None:
    yellow_fill = PatternFill(fill_type="solid", fgColor="FFF200")
    header_font = Font(bold=True, color="000000")
    technical_headers = list(dataframe.columns)
    descriptive_headers = [descriptions.get(column, column) for column in technical_headers]

    for column_number, value in enumerate(technical_headers, 1):
        cell = worksheet.cell(1, column_number, value)
        cell.fill = yellow_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for column_number, value in enumerate(descriptive_headers, 1):
        cell = worksheet.cell(2, column_number, value)
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for column_number, column_name in enumerate(technical_headers, 1):
        values = [column_name, descriptive_headers[column_number - 1], *dataframe[column_name].fillna("").astype(str).head(500).tolist()]
        worksheet.column_dimensions[get_column_letter(column_number)].width = min(max(map(len, values)) + 2, 35)
        if column_name in text_columns:
            for row_number in range(3, worksheet.max_row + 1):
                worksheet.cell(row_number, column_number).number_format = "@"

    worksheet.freeze_panes = "A3"
    worksheet.row_dimensions[1].height = 18
    worksheet.row_dimensions[2].height = 18

def export_excel(headers: pd.DataFrame, lines: pd.DataFrame, output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    header_descriptions = {
        "txtempresa_id": "Empresa", "txtprevivent_id": "Previsión", "fx_cod_art": "Código Artículo",
        "fx_fab_prev": "Fábrica destino", "fx_fab_prev_id": "ID Fábrica Destino", "fx_master_prev": "Master",
        "fx_year_prev": "Año", "txtdesc_prevta": "Descripción", "txtfealta": "Fecha de alta",
        "txtobservacion": "Observaciones", "fx_grupo_cliente": "Cliente",
    }
    line_descriptions = {
        "pnl_previvent_lin.txtempresa_id": "Empresa", "pnl_previvent_lin.txtprevivent_id": "Previsión",
        "txtarticulo_id": "Artículo", "txtfenecesidad_id": "Fecha de necesidad", "txtcant_prevista": "Cantidad prevista",
    }
    header_text_columns = {
        "txtempresa_id", "txtprevivent_id", "fx_cod_art", "fx_fab_prev", "fx_fab_prev_id",
        "fx_master_prev", "fx_year_prev", "fx_grupo_cliente",
    }
    line_text_columns = {"pnl_previvent_lin.txtempresa_id", "pnl_previvent_lin.txtprevivent_id", "txtarticulo_id"}

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        headers.to_excel(writer, sheet_name="pp_previvent", index=False, header=False, startrow=2)
        lines.to_excel(writer, sheet_name="pnl_previvent_lin", index=False, header=False, startrow=2)
        format_sheet(writer.book["pp_previvent"], headers, header_descriptions, header_text_columns)
        format_sheet(writer.book["pnl_previvent_lin"], lines, line_descriptions, line_text_columns)

def export_sales_excel(
    sale_lines: list[dict],
    df_last_delivery: pd.DataFrame,
    df_norevia_deliveries: pd.DataFrame,
    output_file: Path
) -> None:

    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    df_sales = pd.DataFrame(sale_lines)

    # Último día de la semana actual (domingo)
    today = pd.Timestamp.today().normalize()
    end_current_week = today + pd.Timedelta(days=6 - today.weekday())

    # Convertir la fecha a datetime
    if not df_sales.empty:
        df_sales["Fecha recogida"] = pd.to_datetime(
            df_sales["Fecha recogida"], errors="coerce"
        )

    # Hoja Ventas
    sales_columns = {
        "Artículo": "Article code",
        "Artículo Cliente": "Customer article code",
        "Planta": "Production plant",
        "Cliente": "Customer",
        "Fecha recogida": "Pickup date",
        "Cantidad": "Quantity",
        "Plan Entrega": "Delivery schedule",
    }

    # Hoja Últimos albaranes
    delivery_note_columns = {
        "Albarán": "Delivery note",
        "Cliente": "Customer",
        "Grupo cliente": "Customer group",
        "Artículo": "Article code",
        "Cantidad albaranada": "Delivered quantity",
        "Fecha albarán": "Delivery note date",
        "Sección": "Section",
        "Plan entrega": "Delivery schedule",
        "Pedido": "Purchase order",
        "Linea pedido": "Order line",
        "Fecha entrega pedido": "Order delivery date",
        "Cantidad pedido": "Order quantity",
        "Cantidad servida": "Served quantity",
        "Cantidad pendiente": "Pending quantity",
    }

    # Hoja Entregas NOREVIA
    norevia_columns = {
        "Material": "Material code",
        "Descripción de Material": "Material description",
        "Cantidad de entrega": "Delivery quantity",
        "Pedido de compras": "Purchase order",
        "Fecha de recogida": "Pickup date",
        "Fecha de llegada": "Arrival date",
        "Número de Planta": "Plant number",
        "Planta": "Plant",
        "Entrega externa": "External delivery",
        "Envío": "Shipment",
    }

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:

        # Hoja 1: Ventas
        df_sales.rename(columns=sales_columns).to_excel(writer, sheet_name="Sales", index=False)

        # Hoja 2: Últimos albaranes
        df_last_delivery.rename(columns=delivery_note_columns).to_excel(
            writer,
            sheet_name="Last Deliveries",
            index=False
        )

        df_norevia_deliveries.rename(columns=norevia_columns).to_excel(writer, sheet_name="NOREVIA Deliveries", index=False)

        ws_sales = writer.sheets["Sales"]
        ws_deliveries = writer.sheets["Last Deliveries"]
        ws_norevia = writer.sheets["NOREVIA Deliveries"]

        # Formato de encabezados
        header_fill = PatternFill(
            fill_type="solid",
            fgColor="D9EAF7"
        )

        header_font = Font(bold=True)

        for ws in [ws_sales, ws_deliveries, ws_norevia]:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font

            # Ajustar ancho de columnas
            for column in ws.columns:
                column_letter = column[0].column_letter

                max_length = max(
                    len(str(cell.value))
                    if cell.value is not None else 0
                    for cell in column
                )

                ws.column_dimensions[column_letter].width = min(
                    max_length + 2, 35
                )

        # Resaltar ventas posteriores a la semana actual
        yellow_fill = PatternFill(
            fill_type="solid",
            fgColor="FFF2CC"
        )

        red_fill = PatternFill(
            fill_type="solid",
            fgColor="FF0000"
        )

        green_fill = PatternFill(
            fill_type="solid",
            fgColor="00FF00"
        )

        if not df_sales.empty:
            for row_index, sale in df_sales.iterrows():

                date = sale["Fecha recogida"]

                if pd.notna(date) and date.normalize() > end_current_week:

                    excel_row = row_index + 2

                    for cell in ws_sales[excel_row]:
                        cell.fill = yellow_fill
                

        # Mostrar las fechas NOREVIA como dd/mm/aaaa en Excel
        for column_name in ["Fecha de recogida", "Fecha de llegada"]:

            column_index = (
                df_norevia_deliveries.columns.get_loc(column_name) + 1
            )

            for row_index in range(2, ws_norevia.max_row + 1):
                cell = ws_norevia.cell(row_index, column_index)
                cell.number_format = "DD/MM/YYYY"

def archive_files(files: list[Path], historical_dir: Path | str = HISTORICAL_DIR) -> int:
    destination = Path(historical_dir) / datetime.now().strftime("%Y-%m-%d")
    destination.mkdir(parents=True, exist_ok=True)
    archived_count = 0

    for source in files:
        if not source.exists():
            continue
        target = destination / source.name
        if target.exists():
            target = destination / f"{source.stem}_{datetime.now():%H%M%S}_{archived_count + 1}{source.suffix}"
        shutil.move(str(source), str(target))
        archived_count += 1

    return archived_count

def run_pipeline(
    selections: list[FileSelection],
    master_file: Path | str = MASTER_FILE,
    output_file: Path | str = OUTPUT_FILE,
    email_recipients: list[str] | None = None,
    progress_callback: ProgressCallback | None = None,
) -> PipelineResult:
    
    ensure_directories()
    output_file = Path(output_file)
    result = PipelineResult(output_file=output_file)

    notify(
        progress_callback,
        None,
        "maestro",
        0,
        1,
        "Actualizando y cargando datos desde ERP..."
    )
    try:
        master_dictionary, article_dictionary, last_delivery_notes = load_exact_master(master_file)
    except Exception as exc:
        notify(
            progress_callback,
            None,
            "error",
            0,
            1,
            "No se han podido actualizar o cargar los datos de ERP"
        )
        result.errors.append(
            f"No se ha podido actualizar o cargar el maestro: {exc}"
        )
        return result

    notify(
        progress_callback,
        None,
        "maestro",
        1,
        1,
        "Datos de ERP actualizados y cargados correctamente"
    )

    active_selections = [selection for selection in selections if not selection.omitted and selection.client and not selection.error]
    if not active_selections:
        result.errors.append("No hay archivos verificados para procesar")
        return result

    all_lines = []
    registered_headers = {}
    processed_articles = set()
    sale_lines = []
    current_week = datetime.now().isocalendar().week

    for file_index, selection in enumerate(active_selections, 1):
        path = selection.path
        file_result = FileProcessResult(path=path, client=selection.client)
        result.file_results.append(file_result)
        notify(progress_callback, path, "archivo", file_index - 1, len(active_selections), f"Procesando {path.name}")

        adapter = get_adapter(path, selection.client, inspect_structure=False)
        if adapter is None:
            file_result.errors.append(f"No existe adaptador para {selection.client}")
            notify(progress_callback, path, "error", 0, 0, file_result.errors[-1])
            continue

        try:
            if selection.client.upper() == "ZENTURIX":
                adapted = adapter.adapt(path, plant=selection.plant)
            else:
                adapted = adapter.adapt(path)
        except Exception as exc:
            file_result.errors.append(str(exc))
            notify(progress_callback, path, "error", 0, 0, str(exc))
            continue

        file_result.source_rows = adapted.source_rows
        file_result.adapted_rows = adapted.adapted_rows
        file_result.skipped_rows = adapted.skipped_rows
        file_result.omission_reasons.update(adapted.omission_reasons)
        file_result.warnings.extend(adapted.warnings)

        client = selection.client.upper()

        if client == "NOREVIA":
            next_week_forecast = adapted.next_week_forecast

            for _, row in next_week_forecast.iterrows():
                plant = str(row["Planta"]).strip().upper()
                customer_sku = str(row["Material_Cliente"]).strip()

                erp_sku, client_id = article_dictionary.get((customer_sku, client, plant), (None, None))
                master_information = master_dictionary.get((plant, client))

                if erp_sku is not None and master_information is not None: 
                    sale_lines.append({
                        "Artículo": erp_sku,
                        "Artículo Cliente": customer_sku,
                        "Planta": plant,
                        "Cliente": client_id,
                        "Fecha recogida": row["Fecha_DT"],
                        "Cantidad": row["Cantidad"],
                        "Plan Entrega": row["Plan Entrega"],
                    })

                    if erp_sku not in processed_articles:
                        processed_articles.add((erp_sku))

        total_rows = len(adapted.dataframe)

        for row_index, (_, row) in enumerate(adapted.dataframe.iterrows(), 1):
            plant = str(row["Planta"]).strip().upper()
            customer_sku = str(row["Material_Cliente"]).strip()

            # ZENTURIX: buscar por planta, cliente y artículo en el maestro para obtener la previsión correspondiente
            if client.upper() == "ZENTURIX":
                erp_sku = article_dictionary.get((customer_sku,))

                master_information = (
                    master_dictionary.get((plant, client, str(erp_sku).strip()))
                    if erp_sku is not None
                    else None
                )
            elif client.upper() == "NOREVIA":
                erp_sku = article_dictionary.get((customer_sku, client, plant), [None, None])[0]
                master_information = master_dictionary.get((plant, client))
            else:
                erp_sku = article_dictionary.get((customer_sku, client), [None, None])[0]
                master_information = master_dictionary.get((plant, client))   
            

            if erp_sku is None:
                file_result.unmapped_rows += 1
                add_reason(file_result.omission_reasons, f"Sin equivalencia de artículo {customer_sku} para cliente {client}")
            elif master_information is None:
                file_result.unmapped_rows += 1

                if client.upper() == "ZENTURIX":
                    reason = (f"Sin previsión en maestro para cliente {client}, planta {plant} y artículo {erp_sku}")
                else:
                    reason = f"Sin previsión en maestro para cliente {client} y planta {plant}"
                
                add_reason(file_result.omission_reasons, reason)
                
            else:
                file_result.mapped_rows += 1
                forecast_id = master_information["txtprevivent_id"]

                if forecast_id not in registered_headers:
                    registered_headers[forecast_id] = {
                        "txtempresa_id": master_information["txtempresa_id"],
                        "txtprevivent_id": forecast_id,
                        "fx_cod_art": master_information["fx_cod_art"],
                        "fx_fab_prev": master_information["fx_fab_prev"],
                        "fx_fab_prev_id": master_information["fx_fab_prev_id"],
                        "fx_master_prev": master_information["fx_master_prev"],
                        "fx_year_prev": master_information["fx_year_prev"],
                        "txtdesc_prevta": f"W{current_week}.{client}",
                        "txtfealta": master_information["txtfealta"],
                        "txtobservacion": master_information["txtobservacion"],
                        "fx_grupo_cliente": client,
                    }

                all_lines.append({
                    "empresa_id": master_information["txtempresa_id"],
                    "prevision_id": forecast_id,
                    "material_erp": erp_sku,
                    "fecha_necesidad": row["Fecha_DT"],
                    "cantidad": row["Cantidad"],
                    "tipo_frecuencia": row["Tipo_Frecuencia"],
                    "cliente": client,
                })

            if row_index == total_rows or row_index % 100 == 0:
                notify(
                    progress_callback,
                    path,
                    "lineas",
                    row_index,
                    total_rows,
                    f"{row_index}/{total_rows} revisadas; {file_result.mapped_rows} incorporadas; {file_result.unmapped_rows} omitidas por maestro",
                )

        file_result.success = True
        notify(
            progress_callback,
            path,
            "completado",
            total_rows,
            total_rows,
            f"Finalizado: {file_result.mapped_rows} incorporadas y {file_result.total_omitted_rows} omitidas",
        )

    if not all_lines:
        result.errors.append("No se ha generado ninguna línea de previsión")
        return result

    notify(progress_callback, None, "excel", 0, 1, "Agrupando líneas y generando el Excel")

    df_last_delivery = last_delivery_notes[last_delivery_notes["Artículo"].isin(processed_articles)].copy()

    # Comprobar si existe el archivo de entregas NOREVIA
    norevia_file = Path(NOREVIA_DELIVERY_NOTES_FILE)

    sales_report_generated = False

    if not norevia_file.is_file():
        result.errors.append(
            f"No se ha podido generar el informe de ventas NOREVIA: "
            f"no se ha encontrado el archivo {norevia_file}"
        )
    elif not sale_lines:
        result.errors.append(
            "No se ha podido generar el informe de ventas NOREVIA: "
            "no se han encontrado líneas de ventas para NOREVIA"
        )

    else:

        try:
            # Leer y procesar las entregas NOREVIA
            df_norevia_deliveries = load_norevia_delivery_notes(norevia_file)

            # Generar el informe de ventas con las tres hojas
            export_sales_excel(
                sale_lines=sale_lines,
                df_last_delivery=df_last_delivery,
                df_norevia_deliveries=df_norevia_deliveries,
                output_file=UPCOMING_SALES_FILE
            )

            sales_report_generated = True

        except Exception as exc:
            result.errors.append(
                f"No se ha podido generar el informe de ventas NOREVIA: {exc}"
            )


    total_dataframe = pd.DataFrame(all_lines)
    grouped_dataframe = total_dataframe.groupby(
        ["empresa_id", "prevision_id", "material_erp", "tipo_frecuencia", "cliente","fecha_necesidad"],
        as_index=False,
    )["cantidad"].sum()

    completed_dataframe = fill_missing_dates(grouped_dataframe)

    # Guardar snapshot para el cálculo histórico de precisión.
    try:
        save_forecast_snapshot(
            forecasts=completed_dataframe,
            registered_headers=registered_headers,
            history_file=FORECAST_HISTORY_FILE,
        )
    except Exception as exc:
        result.errors.append(
            f"Las previsiones se han procesado correctamente, "
            f"pero no se ha podido actualizar el histórico de precisión: {exc}"
        )

    # Generar informe de precisión de las previsiones.
    try:
        export_forecast_accuracy(
            history_file=FORECAST_HISTORY_FILE,
            output_file=FORECAST_ACCURACY_FILE,
            accuracy_history_file=FORECAST_ACCURACY_HISTORY_FILE,
            delivery_notes=last_delivery_notes,
        )
    except Exception as exc:
        from tkinter import messagebox
        messagebox.showerror("Error en el informe de precisión", repr(exc))
        result.errors.append(
            f"El histórico se ha actualizado correctamente, "
            f"pero no se ha podido generar el informe de precisión: {exc}"
        )
        
    # Generar report de variaciones de previsión superiores al 20%.
    try:
        generate_forecast_variation_report(
            new_forecasts=completed_dataframe,
            registered_headers=registered_headers,
            master_file=master_file,
            output_file=FORECAST_REPORT_FILE,
            threshold=20,
            months_ahead=6,
        )
    except Exception as exc:
        result.errors.append(
            f"El Excel de previsiones se ha podido procesar, "
            f"pero no se ha podido generar el report de cambios: {exc}"
        )

    line_rows = [{
        "pnl_previvent_lin.txtempresa_id": row["empresa_id"],
        "pnl_previvent_lin.txtprevivent_id": row["prevision_id"],
        "txtarticulo_id": row["material_erp"],
        "txtfenecesidad_id": row["fecha_necesidad"].strftime("%d/%m/%Y"),
        "txtcant_prevista": row["cantidad"],
    } for _, row in completed_dataframe.iterrows()]

    header_dataframe = pd.DataFrame(list(registered_headers.values()))
    line_dataframe = pd.DataFrame(line_rows)

    header_dataframe = header_dataframe.sort_values(by=["txtprevivent_id"]).reset_index(drop=True)

    line_dataframe["_fecha_orden"] = pd.to_datetime(line_dataframe["txtfenecesidad_id"], format="%d/%m/%Y")
    line_dataframe = line_dataframe.sort_values(by=["pnl_previvent_lin.txtprevivent_id", "txtarticulo_id", "_fecha_orden"]).drop(columns=["_fecha_orden"]).reset_index(drop=True)

    try:
        export_excel(header_dataframe, line_dataframe, output_file)
    except PermissionError:
        result.errors.append("No se ha podido guardar el Excel. Comprueba que el archivo de salida no esté abierto")
        return result
    except Exception as exc:
        result.errors.append(f"No se ha podido generar el Excel: {exc}")
        return result

    result.header_records = len(header_dataframe)
    result.final_line_records = len(line_dataframe)
    result.success = True
    notify(progress_callback, None, "excel", 1, 1, "Excel generado correctamente")

    gmail_password = os.getenv("FORECAST_GMAIL_PASSWORD")

    if not email_recipients:
        pass

    elif not gmail_password:
        result.errors.append(
            "No se ha enviado el forecast report: "
            "no está configurada la variable FORECAST_GMAIL_PASSWORD."
        )

    else:
        try:
            report_files = [Path(FORECAST_REPORT_FILE)]

            if sales_report_generated:
                report_files.append(Path(UPCOMING_SALES_FILE))
                
            send_forecast_report(
                sender=EMAIL_SENDER,
                password=gmail_password,
                recipients=email_recipients,
                report_files=report_files,
            )
        except Exception as exc:
            result.errors.append(
                f"El report se ha generado correctamente, "
                f"pero no se ha podido enviar por correo: {exc}"
            )

    return result