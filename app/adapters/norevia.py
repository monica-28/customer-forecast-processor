from pathlib import Path
import pandas as pd
from app.models import AdapterResult
from .base import BaseAdapter

class NOREVIAAdapter(BaseAdapter):
    client_name = "NOREVIA"
    required_columns = {"Cantidad abierta", "Fecha de recogida", "Fecha de Entrega", "Planta", "Material", "Documento compras"}

    def can_handle(self, filename: str) -> bool:
        name = filename.lower()
        return any(keyword in name for keyword in ("norevia", "planificación", "planificacion", "ordenes", "orders"))

    @staticmethod
    def _read(filepath: Path, nrows: int | None = None) -> pd.DataFrame:
        if filepath.suffix.lower() == ".csv":
            return pd.read_csv(filepath, sep=None, engine="python", encoding="utf-8-sig", nrows=nrows)
        return pd.read_excel(filepath, nrows=nrows)

    def inspect(self, filepath: Path) -> bool:
        try:
            dataframe = self._read(filepath, 5)
            columns = {str(column).strip().replace("\ufeff", "") for column in dataframe.columns}
            return self.required_columns.issubset(columns)
        except Exception:
            return False

    @staticmethod
    def add_reason(reasons: dict[str, int], reason: str, count: int) -> None:
        if count > 0:
            reasons[reason] = reasons.get(reason, 0) + count

    def adapt(self, filepath: Path) -> AdapterResult:
        dataframe = self._read(filepath)
        source_rows = len(dataframe)
        omission_reasons: dict[str, int] = {}
        warnings: list[str] = []
        dataframe.columns = [str(column).strip().replace("\ufeff", "") for column in dataframe.columns]
        missing_columns = self.required_columns - set(dataframe.columns)
        if missing_columns:
            raise ValueError(f"Faltan columnas obligatorias: {', '.join(sorted(missing_columns))}")

        raw_amount = dataframe["Cantidad abierta"].astype("string").str.strip()
        normalized_amount = raw_amount.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
        invalid_amount = pd.to_numeric(normalized_amount, errors="coerce").isna() & raw_amount.notna() & raw_amount.ne("")
        self.add_reason(omission_reasons, "Cantidad no válida convertida a 0", int(invalid_amount.sum()))
        dataframe["Cantidad"] = pd.to_numeric(normalized_amount, errors="coerce").fillna(0.0)

        dataframe["Fecha_DT"] = pd.to_datetime(dataframe["Fecha de recogida"], format="%d.%m.%Y", errors="coerce")
        dataframe["Fecha_Entrega_DT"] = pd.to_datetime(dataframe["Fecha de Entrega"], format="%d.%m.%Y", errors="coerce")

        zero_without_pickup_date = dataframe["Fecha_DT"].isna() & dataframe["Cantidad"].eq(0)
        self.add_reason(omission_reasons, "Sin fecha de recogida y con cantidad 0", int(zero_without_pickup_date.sum()))
        dataframe = dataframe.loc[~zero_without_pickup_date].copy()

        normalized_plant = (dataframe["Planta"].astype("string").str.strip().str.split(".", regex=False).str[0])

        calculate_from_delivery = dataframe["Fecha_DT"].isna() & dataframe["Cantidad"].ne(0) & dataframe["Fecha_Entrega_DT"].notna()
        calculate_14_days = calculate_from_delivery & normalized_plant.isin(["7101", "7103"])
        calculate_7_days = calculate_from_delivery & ~normalized_plant.isin(["7101", "7103"])

        count_14_days = int(calculate_14_days.sum())
        if count_14_days:  
            warnings.append(f"{count_14_days} fechas de recogida calculadas como fecha de entrega menos 14 días (Plantas 7101 y 7103)")
        dataframe.loc[calculate_14_days, "Fecha_DT"] = dataframe.loc[calculate_14_days, "Fecha_Entrega_DT"] - pd.Timedelta(days=14)

        count_7_days = int(calculate_7_days.sum())
        if count_7_days:
            warnings.append(f"{count_7_days} fechas de recogida calculadas como fecha de entrega menos 7 días")
        dataframe.loc[calculate_7_days, "Fecha_DT"] = dataframe.loc[calculate_7_days, "Fecha_Entrega_DT"] - pd.Timedelta(days=7)

        invalid_date = dataframe["Fecha_DT"].isna()
        self.add_reason(omission_reasons, "Sin fecha de recogida ni fecha de entrega válida", int(invalid_date.sum()))
        dataframe = dataframe.loc[~invalid_date].copy()

        empty_plant = dataframe["Planta"].isna() | dataframe["Planta"].astype("string").str.strip().isin(["", "<NA>", "nan"])
        self.add_reason(omission_reasons, "Planta vacía", int(empty_plant.sum()))
        dataframe = dataframe.loc[~empty_plant].copy()

        empty_material = dataframe["Material"].isna() | dataframe["Material"].astype("string").str.strip().isin(["", "<NA>", "nan"])
        self.add_reason(omission_reasons, "Material de cliente vacío", int(empty_material.sum()))
        dataframe = dataframe.loc[~empty_material].copy()

        if not dataframe.empty:
            today = pd.Timestamp.today().normalize()
            current_monday = today - pd.Timedelta(days=today.weekday())
            next_monday = current_monday + pd.Timedelta(days=7)
            following_monday = current_monday + pd.Timedelta(days=14)

            # Create dataframe for the following week forecast with the raw dates
            next_week_dataframe = dataframe.loc[(dataframe["Fecha_DT"] >= current_monday) & (dataframe["Fecha_DT"] < following_monday)].copy()
            #next_week_dataframe = dataframe.loc[(dataframe["Fecha_DT"] < following_monday) & (dataframe["Cantidad"] > 0)].copy()
            next_week_dataframe["Planta"] = next_week_dataframe["Planta"].astype("string").str.strip().str.split(".", regex=False).str[0]
            next_week_dataframe["Material_Cliente"] = next_week_dataframe["Material"].astype("string").str.strip()
            next_week_dataframe["Plan Entrega"] = next_week_dataframe["Documento compras"].astype("string").str.strip()
            next_week_dataframe= next_week_dataframe[["Planta", "Material_Cliente", "Fecha_DT", "Cantidad", "Plan Entrega"]].reset_index(drop=True)

            previous_week = dataframe["Fecha_DT"] < current_monday
            self.add_reason(omission_reasons, "Semana anterior a la semana actual", int(previous_week.sum()))
            dataframe = dataframe.loc[~previous_week].copy()

            dataframe["Fecha_DT"] = dataframe["Fecha_DT"] - pd.to_timedelta(dataframe["Fecha_DT"].dt.weekday, unit="D")

        output_columns = ["Planta", "Material_Cliente", "Fecha_DT", "Cantidad", "Cliente_Tag", "Tipo_Frecuencia"]
        sales_columns = ["Planta", "Material_Cliente", "Fecha_DT", "Cantidad", "Plan Entrega"]
        if dataframe.empty:
            skipped_rows = sum(count for reason, count in omission_reasons.items() if reason != "Cantidad no válida convertida a 0")
            return AdapterResult(pd.DataFrame(columns=output_columns), source_rows, 0, skipped_rows, omission_reasons, warnings, pd.DataFrame(columns=sales_columns))

        dataframe["Planta"] = dataframe["Planta"].astype("string").str.strip().str.split(".", regex=False).str[0]
        dataframe["Material_Cliente"] = dataframe["Material"].astype("string").str.strip()
        dataframe["Cliente_Tag"] = self.client_name
        dataframe["Tipo_Frecuencia"] = "SEMANAL"
        result = dataframe[output_columns].reset_index(drop=True)
        skipped_rows = source_rows - len(result)
        return AdapterResult(result, source_rows, len(result), skipped_rows, omission_reasons, warnings, next_week_dataframe)