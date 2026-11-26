from pathlib import Path
import pandas as pd
from app.models import AdapterResult
from .base import BaseAdapter

class VeltrixaAdapter(BaseAdapter):
    client_name = "VELTRIXA"
    required_columns = {"Nombre de fábrica", "Número del material (cliente)", "Número de material (proveedor)"}

    def can_handle(self, filename: str) -> bool:
        return "veltrixa" in filename.lower()

    def inspect(self, filepath: Path) -> bool:
        if filepath.suffix.lower() == ".csv":
            return False
        try:
            dataframe = pd.read_excel(filepath, nrows=5)
            columns = {str(column).strip() for column in dataframe.columns}
            has_demand = any("Cantidad de demanda total" in column and "n/a" not in column.lower() for column in columns)
            return self.required_columns.issubset(columns) and has_demand
        except Exception:
            return False

    @staticmethod
    def add_reason(reasons: dict[str, int], reason: str, count: int) -> None:
        if count > 0:
            reasons[reason] = reasons.get(reason, 0) + count

    def adapt(self, filepath: Path) -> AdapterResult:
        dataframe = pd.read_excel(filepath)
        dataframe.columns = [str(column).strip() for column in dataframe.columns]
        omission_reasons: dict[str, int] = {}
        warnings: list[str] = []
        missing_columns = self.required_columns - set(dataframe.columns)
        if missing_columns:
            raise ValueError(f"Faltan columnas obligatorias: {', '.join(sorted(missing_columns))}")

        demand_columns = [column for column in dataframe.columns if "Cantidad de demanda total" in str(column) and "n/a" not in str(column).lower()]
        if not demand_columns:
            raise ValueError("No se han encontrado columnas mensuales de demanda total")

        melted = pd.melt(
            dataframe,
            id_vars=["Nombre de fábrica", "Número del material (cliente)", "Número de material (proveedor)"],
            value_vars=demand_columns,
            var_name="Mes_Raw",
            value_name="Cantidad",
        )
        source_rows = len(melted)

        raw_amount = melted["Cantidad"]
        invalid_amount = pd.to_numeric(raw_amount, errors="coerce").isna() & raw_amount.notna() & raw_amount.astype("string").str.strip().ne("")
        self.add_reason(omission_reasons, "Cantidad no válida convertida a 0", int(invalid_amount.sum()))
        melted["Cantidad"] = pd.to_numeric(raw_amount, errors="coerce").fillna(0.0)

        melted["Mes_Texto"] = melted["Mes_Raw"].astype(str).str.split(" - ").str[0].str.strip()
        melted["Fecha_DT"] = pd.to_datetime(melted["Mes_Texto"], format="%b-%Y", errors="coerce")

        invalid_date = melted["Fecha_DT"].isna()
        self.add_reason(omission_reasons, "Mes o fecha mensual no reconocida", int(invalid_date.sum()))
        melted = melted.loc[~invalid_date].copy()

        empty_plant = melted["Nombre de fábrica"].isna() | melted["Nombre de fábrica"].astype("string").str.strip().isin(["", "<NA>", "nan"])
        self.add_reason(omission_reasons, "Nombre de fábrica vacío", int(empty_plant.sum()))
        melted = melted.loc[~empty_plant].copy()

        empty_material = melted["Número del material (cliente)"].isna() | melted["Número del material (cliente)"].astype("string").str.strip().isin(["", "<NA>", "nan"])
        self.add_reason(omission_reasons, "Material de cliente vacío", int(empty_material.sum()))
        melted = melted.loc[~empty_material].copy()

        first_current_month = pd.Timestamp.today().normalize().replace(day=1)
        previous_month = melted["Fecha_DT"] < first_current_month
        self.add_reason(omission_reasons, "Mes anterior al mes actual", int(previous_month.sum()))
        melted = melted.loc[~previous_month].copy()

        melted["Planta"] = melted["Nombre de fábrica"].astype("string").str.strip()
        melted["Material_Cliente"] = melted["Número del material (cliente)"].astype("string").str.strip()
        melted["Cliente_Tag"] = self.client_name
        melted["Tipo_Frecuencia"] = "MENSUAL"
        result = melted[["Planta", "Material_Cliente", "Fecha_DT", "Cantidad", "Cliente_Tag", "Tipo_Frecuencia"]].reset_index(drop=True)
        skipped_rows = source_rows - len(result)
        return AdapterResult(result, source_rows, len(result), skipped_rows, omission_reasons, warnings)