from pathlib import Path
import pandas as pd
from openpyxl.styles import PatternFill
def generate_forecast_variation_report(
    new_forecasts: pd.DataFrame,
    registered_headers: dict,
    master_file: Path | str,
    output_file: Path | str,
    threshold: float = 20.0,
    months_ahead: int = 6,
) -> pd.DataFrame:
    """
    Compara las nuevas previsiones con las previsiones actuales de ERP
    (hoja 'previvent_actual' de Maestro_Previsiones.xlsx).
    El análisis:
    - Agrupa las previsiones por mes.
    - Analiza únicamente los próximos `months_ahead` meses naturales,
      incluyendo el mes actual.
    - Detecta aumentos superiores al threshold.
    - Detecta reducciones superiores al threshold.
    - Detecta nuevas previsiones cuando antes había 0 unidades.
    - Muestra la variación tanto en unidades como en porcentaje.
    - Alterna el color de las filas cada vez que cambia de artículo.
    """
    master_file = Path(master_file)
    output_file = Path(output_file)
    # ---------------------------------------------------------
    # 1. PERÍODO DE ANÁLISIS
    # ---------------------------------------------------------
    today = pd.Timestamp.today().normalize()
    first_month = today.to_period("M").to_timestamp()
    last_month = (
        first_month.to_period("M") + (months_ahead - 1)
    ).to_timestamp()
    # ---------------------------------------------------------
    # 2. PREVISIONES ACTUALES DE ERP
    # ---------------------------------------------------------
    current = pd.read_excel(
        master_file,
        sheet_name="previvent_actual",
        dtype={
            "xarticulo_id": str,
            "xempresa_id": str,
            "xprevivent_id": str,
        },
    )
    # Limpiar ID de previsión
    current["xprevivent_id"] = (
        current["xprevivent_id"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.zfill(6)
    )
    # Limpiar código de artículo
    current["xarticulo_id"] = (
        current["xarticulo_id"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )
    # Fecha
    current["xfenecesidad_id"] = pd.to_datetime(
        current["xfenecesidad_id"],
        errors="coerce",
        dayfirst=True,
    )
    # Cantidad
    current["xcant_prevista"] = pd.to_numeric(
        current["xcant_prevista"],
        errors="coerce",
    ).fillna(0)
    current = current.dropna(
        subset=["xfenecesidad_id"]
    )
    # Convertir la fecha al mes
    current["mes"] = (
        current["xfenecesidad_id"]
        .dt.to_period("M")
        .dt.to_timestamp()
    )
    # Solo próximos 6 meses
    current = current[
        current["mes"].between(
            first_month,
            last_month,
        )
    ]
    # Agrupar previsiones actuales por mes
    current_monthly = (
        current.groupby(
            [
                "xempresa_id",
                "xprevivent_id",
                "xarticulo_id",
                "mes",
            ],
            as_index=False,
        )["xcant_prevista"]
        .sum()
        .rename(
            columns={
                "xempresa_id": "empresa_id",
                "xprevivent_id": "prevision_id",
                "xarticulo_id": "material_erp",
                "xcant_prevista": "prevision_actual",
            }
        )
    )
    # ---------------------------------------------------------
    # 3. NUEVAS PREVISIONES
    # ---------------------------------------------------------
    new = new_forecasts.copy()
    new["prevision_id"] = (
        new["prevision_id"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.zfill(6)
    )
    new["material_erp"] = (
        new["material_erp"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )
    new["fecha_necesidad"] = pd.to_datetime(
        new["fecha_necesidad"],
        errors="coerce",
    )
    new["cantidad"] = pd.to_numeric(
        new["cantidad"],
        errors="coerce",
    ).fillna(0)
    new = new.dropna(
        subset=["fecha_necesidad"]
    )
    # Convertir fecha al mes
    new["mes"] = (
        new["fecha_necesidad"]
        .dt.to_period("M")
        .dt.to_timestamp()
    )
    # Solo próximos 6 meses
    new = new[
        new["mes"].between(
            first_month,
            last_month,
        )
    ]
    # Agrupar nuevas previsiones por mes
    new_monthly = (
        new.groupby(
            [
                "empresa_id",
                "prevision_id",
                "material_erp",
                "mes",
            ],
            as_index=False,
        )["cantidad"]
        .sum()
        .rename(
            columns={
                "cantidad": "prevision_nueva"
            }
        )
    )
    # ---------------------------------------------------------
    # 4. COMPARAR PREVISIÓN ACTUAL Y NUEVA
    # ---------------------------------------------------------
    comparison = new_monthly.merge(
        current_monthly,
        on=[
            "empresa_id",
            "prevision_id",
            "material_erp",
            "mes",
        ],
        how="left",
    )
    # Si no existe actualmente, se considera 0
    comparison["prevision_actual"] = (
        comparison["prevision_actual"]
        .fillna(0)
    )
    # ---------------------------------------------------------
    # 5. VARIACIÓN EN UNIDADES
    # ---------------------------------------------------------
    comparison["variacion_unidades"] = (
        comparison["prevision_nueva"]
        - comparison["prevision_actual"]
    )
    # ---------------------------------------------------------
    # 6. CATEGORÍA Y VARIACIÓN %
    # ---------------------------------------------------------
    comparison["variacion_pct"] = pd.NA
    comparison["categoria"] = ""
    # Nuevas previsiones
    mask_new_forecast = (
        (comparison["prevision_actual"] == 0)
        & (comparison["prevision_nueva"] > 0)
    )
    comparison.loc[
        mask_new_forecast,
        "categoria",
    ] = "NEW FORECAST"
    # Solo se puede calcular % si la previsión anterior es > 0
    mask_existing = (
        comparison["prevision_actual"] > 0
    )
    comparison.loc[
        mask_existing,
        "variacion_pct",
    ] = (
        (
            comparison.loc[
                mask_existing,
                "prevision_nueva",
            ]
            - comparison.loc[
                mask_existing,
                "prevision_actual",
            ]
        )
        / comparison.loc[
            mask_existing,
            "prevision_actual",
        ]
        * 100
    )
    comparison["variacion_pct"] = pd.to_numeric(
        comparison["variacion_pct"],
        errors="coerce",
    )
    # ---------------------------------------------------------
    # 7. AUMENTOS > 20 %
    # ---------------------------------------------------------
    mask_increase = (
        comparison["variacion_pct"] > threshold
    )
    comparison.loc[
        mask_increase,
        "categoria",
    ] = f"INCREASE > {threshold:g}%"
    # ---------------------------------------------------------
    # 8. REDUCCIONES > 20 %
    # ---------------------------------------------------------
    mask_reduction = (
        comparison["variacion_pct"] < -threshold
    )
    comparison.loc[
        mask_reduction,
        "categoria",
    ] = f"DECREASE > {threshold:g}%"
    # ---------------------------------------------------------
    # 9. SOLO CAMBIOS RELEVANTES
    # ---------------------------------------------------------
    report = comparison[
        mask_new_forecast
        | mask_increase
        | mask_reduction
    ].copy()
    # ---------------------------------------------------------
    # 10. CLIENTE Y PLANTA
    # ---------------------------------------------------------
    header_information = {
        str(prevision_id).zfill(6): {
            "Cliente": info.get(
                "fx_grupo_cliente",
                "",
            ),
            "Planta": info.get(
                "fx_fab_prev",
                "",
            ),
        }
        for prevision_id, info
        in registered_headers.items()
    }
    report["Cliente"] = report[
        "prevision_id"
    ].map(
        lambda x: header_information.get(
            str(x).zfill(6),
            {},
        ).get(
            "Cliente",
            "",
        )
    )
    report["Planta"] = report[
        "prevision_id"
    ].map(
        lambda x: header_information.get(
            str(x).zfill(6),
            {},
        ).get(
            "Planta",
            "",
        )
    )
    # Mes para mostrar en Excel
    report["Mes"] = (
        report["mes"]
        .dt.strftime("%m/%Y")
    )
    # ---------------------------------------------------------
    # 11. RENOMBRAR COLUMNAS
    # ---------------------------------------------------------
    report = report.rename(
        columns={
            "prevision_id": "Previsión",
            "material_erp": "Código artículo",
            "prevision_actual": "Previsión actual",
            "prevision_nueva": "Previsión nueva",
            "variacion_unidades": "Variación unidades",
            "variacion_pct": "Variación %",
            "categoria": "Categoría",
        }
    )
    # Muy importante para que los bloques por artículo
    # aparezcan juntos en Excel
    report = report.sort_values(
        [
            "Cliente",
            "Planta",
            "Código artículo",
            "mes",
        ]
    ).reset_index(drop=True)
    report = report[
        [
            "Cliente",
            "Planta",
            "Previsión",
            "Código artículo",
            "Mes",
            "Previsión actual",
            "Previsión nueva",
            "Variación unidades",
            "Variación %",
            "Categoría",
        ]
    ]
    # ---------------------------------------------------------
    # 12. GENERAR EXCEL
    # ---------------------------------------------------------
    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    with pd.ExcelWriter(
        output_file,
        engine="openpyxl",
    ) as writer:
        output_columns = {
            "Cliente": "Customer",
            "Planta": "Production plant",
            "Previsión": "Forecast ID",
            "Código artículo": "Article code",
            "Mes": "Month",
            "Previsión actual": "Current forecast",
            "Previsión nueva": "New forecast",
            "Variación unidades": "Change in units",
            "Variación %": "Change (%)",
            "Categoría": "Category",
        }
        report.rename(columns=output_columns).to_excel(
            writer,
            sheet_name="Forecast changes",
            index=False,
        )
        worksheet = writer.book[
            "Forecast changes"
        ]
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = (
            worksheet.dimensions
        )
        # -----------------------------------------------------
        # ANCHOS
        # -----------------------------------------------------
        widths = {
            "A": 18,  # Cliente
            "B": 25,  # Planta
            "C": 12,  # Previsión
            "D": 18,  # Código artículo
            "E": 12,  # Mes
            "F": 18,  # Previsión actual
            "G": 18,  # Previsión nueva
            "H": 20,  # Variación unidades
            "I": 14,  # Variación %
            "J": 22,  # Categoría
        }
        for column, width in widths.items():
            worksheet.column_dimensions[
                column
            ].width = width
        # -----------------------------------------------------
        # FORMATO NUMÉRICO
        # -----------------------------------------------------
        current_column = (
            report.columns.get_loc(
                "Previsión actual"
            ) + 1
        )
        new_column = (
            report.columns.get_loc(
                "Previsión nueva"
            ) + 1
        )
        units_column = (
            report.columns.get_loc(
                "Variación unidades"
            ) + 1
        )
        variation_column = (
            report.columns.get_loc(
                "Variación %"
            ) + 1
        )
        for row in range(
            2,
            worksheet.max_row + 1,
        ):
            # Cantidades
            worksheet.cell(
                row,
                current_column,
            ).number_format = '#,##0.##'
            worksheet.cell(
                row,
                new_column,
            ).number_format = '#,##0.##'
            # +500 / -500
            worksheet.cell(
                row,
                units_column,
            ).number_format = '+#,##0.##;-#,##0.##;0'
            # +25,0 / -30,0
            worksheet.cell(
                row,
                variation_column,
            ).number_format = '+0.0;-0.0;0.0'
        # -----------------------------------------------------
        # COLORES ALTERNOS POR BLOQUE DE ARTÍCULO
        # -----------------------------------------------------
        fill_white = PatternFill(
            fill_type="solid",
            fgColor="FFFFFF",
        )
        fill_alternate = PatternFill(
            fill_type="solid",
            fgColor="EAF2F8",
        )
        client_column = (
            report.columns.get_loc(
                "Cliente"
            ) + 1
        )
        plant_column = (
            report.columns.get_loc(
                "Planta"
            ) + 1
        )
        article_column = (
            report.columns.get_loc(
                "Código artículo"
            ) + 1
        )
        previous_key = None
        use_alternate_fill = False
        for row in range(
            2,
            worksheet.max_row + 1,
        ):
            # Se considera un bloque distinto si cambia
            # cliente, planta o artículo.
            current_key = (
                worksheet.cell(
                    row,
                    client_column,
                ).value,
                worksheet.cell(
                    row,
                    plant_column,
                ).value,
                worksheet.cell(
                    row,
                    article_column,
                ).value,
            )
            if (
                previous_key is not None
                and current_key != previous_key
            ):
                use_alternate_fill = (
                    not use_alternate_fill
                )
            current_fill = (
                fill_alternate
                if use_alternate_fill
                else fill_white
            )
            for cell in worksheet[row]:
                cell.fill = current_fill
            previous_key = current_key
    return report
