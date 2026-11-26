from datetime import timedelta
from pathlib import Path

import pandas as pd

from app.models import AdapterResult
from .base import BaseAdapter


class ZenturixAdapter(BaseAdapter):
    client_name = "ZENTURIX"

    required_columns = {
        "fecha de entrega": {"fecha de entrega", "fe.entrega", "fe. entrega"},
        "material": {"material"},
        "cantidad pendiente": {"cantidad pendiente", "pendiente"},
        "previsión": {"previsión"},
    }

    frequency = "SEMANAL"

    def can_handle(self, filename: str) -> bool:
        name = filename.lower()

        return any(
            keyword in name
            for keyword in (
                "zenturix",
                "carrega",
                "prevision",
                "previsions",
            )
        )

    @staticmethod
    def _clean_column_name(column: object) -> str:
        return str(column).strip().replace("\ufeff", "").lower()

    @classmethod
    def _find_header_row(cls, filepath: Path) -> int:
        if filepath.suffix.lower() == ".csv":
            return 0

        preview = pd.read_excel(
            filepath,
            sheet_name=0,
            header=None,
            nrows=30,
            dtype=object,
        )

        for row_index, row in preview.iterrows():
            values = {
                cls._clean_column_name(value)
                for value in row.tolist()
                if pd.notna(value)
            }

            has_all_required_columns = all(
                any(alias in values for alias in aliases)
                for aliases in cls.required_columns.values()
            )

            if has_all_required_columns:
                return int(row_index)

        expected = [
            " / ".join(sorted(aliases))
            for aliases in cls.required_columns.values()
        ]

        raise ValueError(
            "No se ha encontrado la fila de encabezados. "
            f"Columnas esperadas: {', '.join(expected)}"
        )
    
    @classmethod
    def _read(
        cls,
        filepath: Path,
        nrows: int | None = None,
    ) -> pd.DataFrame:
        if filepath.suffix.lower() == ".csv":
            dataframe = pd.read_csv(
                filepath,
                sep=None,
                engine="python",
                encoding="utf-8-sig",
                dtype=object,
                nrows=nrows,
            )
        else:
            header_row = cls._find_header_row(filepath)

            dataframe = pd.read_excel(
                filepath,
                sheet_name=0,
                header=header_row,
                dtype=object,
                nrows=nrows,
            )

        dataframe.columns = [
            cls._clean_column_name(column)
            for column in dataframe.columns
        ]

        rename_columns = {}

        for canonical_name, aliases in cls.required_columns.items():
            for column in dataframe.columns:
                if column in aliases:
                    rename_columns[column] = canonical_name
                    break

        dataframe = dataframe.rename(columns=rename_columns)

        return dataframe

    def inspect(self, filepath: Path) -> bool:
        try:
            dataframe = self._read(filepath, 5)
            return set(self.required_columns).issubset(dataframe.columns)
        except Exception:
            return False

    @staticmethod
    def add_reason(
        reasons: dict[str, int],
        reason: str,
        count: int,
    ) -> None:
        if count > 0:
            reasons[reason] = reasons.get(reason, 0) + count

    @staticmethod
    def _normalize_amount(series: pd.Series) -> pd.Series:
        """
        Convierte cantidades numéricas admitiendo:

        - 1234
        - 1234,50
        - 1.234,50
        - 1234.50
        """
        raw_amount = series.astype("string").str.strip()

        european_format = raw_amount.str.contains(
            ",",
            na=False,
        )

        normalized_amount = raw_amount.copy()

        normalized_amount.loc[european_format] = (
            normalized_amount.loc[european_format]
            .str.replace(".", "", regex=False)
            .str.replace(",", ".", regex=False)
        )

        normalized_amount.loc[~european_format] = (
            normalized_amount.loc[~european_format]
            .str.replace(",", ".", regex=False)
        )

        return normalized_amount

    def adapt(self, filepath: Path, plant: str | None = None) -> AdapterResult:
        dataframe = self._read(filepath)
        source_rows = len(dataframe)

        omission_reasons: dict[str, int] = {}
        warnings: list[str] = []

        missing_columns = set(self.required_columns) - set(dataframe.columns)

        if plant not in {"BRUMALTA", "VALDORIA"}:
            raise ValueError("No se ha indicado una planta válida.")

        if missing_columns:
            raise ValueError(
                "Faltan columnas obligatorias: "
                f"{', '.join(sorted(missing_columns))}"
            )

        # Solo se procesan las líneas marcadas como previsión.
        forecast_marker = (
            dataframe["previsión"]
            .astype("string")
            .str.strip()
            .fillna("")
        )

        is_forecast = (
            forecast_marker.ne("")
            & forecast_marker.ne("<NA>")
            & forecast_marker.str.lower().ne("nan")
        )

        not_forecast = ~is_forecast

        self.add_reason(
            omission_reasons,
            "Línea sin marca de previsión",
            int(not_forecast.sum()),
        )

        dataframe = dataframe.loc[is_forecast].copy()

        output_columns = [
            "Planta",
            "Material_Cliente",
            "Fecha_DT",
            "Cantidad",
            "Cliente_Tag",
            "Tipo_Frecuencia",
        ]

        if dataframe.empty:
            return AdapterResult(
                pd.DataFrame(columns=output_columns),
                source_rows,
                0,
                source_rows,
                omission_reasons,
                warnings,
            )

        # Conversión de la cantidad pendiente.
        raw_amount = (
            dataframe["cantidad pendiente"]
            .astype("string")
            .str.strip()
        )

        normalized_amount = self._normalize_amount(
            dataframe["cantidad pendiente"]
        )

        numeric_amount = pd.to_numeric(
            normalized_amount,
            errors="coerce",
        )

        invalid_amount = (
            numeric_amount.isna()
            & raw_amount.notna()
            & raw_amount.ne("")
            & raw_amount.ne("<NA>")
            & raw_amount.str.lower().ne("nan")
        )

        self.add_reason(
            omission_reasons,
            "Cantidad pendiente no válida convertida a 0",
            int(invalid_amount.sum()),
        )

        dataframe["Cantidad"] = numeric_amount.fillna(0.0)

        # Conversión de la fecha de entrega.
        dataframe["Fecha_DT"] = pd.to_datetime(
            dataframe["fecha de entrega"],
            errors="coerce",
            dayfirst=True,
        )

        invalid_date = dataframe["Fecha_DT"].isna()

        self.add_reason(
            omission_reasons,
            "Fecha de entrega vacía o no válida",
            int(invalid_date.sum()),
        )

        dataframe = dataframe.loc[~invalid_date].copy()

        # Validación del material del cliente.
        material = (
            dataframe["material"]
            .astype("string")
            .str.strip()
        )

        empty_material = (
            material.isna()
            | material.eq("")
            | material.eq("<NA>")
            | material.str.lower().eq("nan")
        )

        self.add_reason(
            omission_reasons,
            "Material de cliente vacío",
            int(empty_material.sum()),
        )

        dataframe = dataframe.loc[~empty_material].copy()

        if not dataframe.empty:
            today = pd.Timestamp.today().normalize()
            #current_monday = pd.Timestamp(today - timedelta(days=today.weekday())).normalize()
            current_month_start = today.replace(day=1)

            previous_month = (
                dataframe["Fecha_DT"] < current_month_start
            )

            self.add_reason(
                omission_reasons,
                "Mes anterior al mes actual",
                int(previous_month.sum()),
            )

            dataframe = dataframe.loc[~previous_month].copy()

            # Al ser una previsión semanal, cada fecha se asigna
            # al lunes de su semana.
            dataframe["Fecha_DT"] = (
                dataframe["Fecha_DT"]
                - pd.to_timedelta(
                    dataframe["Fecha_DT"].dt.weekday,
                    unit="D",
                )
            )

        if dataframe.empty:
            skipped_rows = source_rows

            return AdapterResult(
                pd.DataFrame(columns=output_columns),
                source_rows,
                0,
                skipped_rows,
                omission_reasons,
                warnings,
            )


        dataframe["Planta"] = plant

        dataframe["Material_Cliente"] = (
            dataframe["material"]
            .astype("string")
            .str.strip()
        )

        dataframe["Cliente_Tag"] = self.client_name
        dataframe["Tipo_Frecuencia"] = self.frequency

        result = (
            dataframe[output_columns]
            .reset_index(drop=True)
        )

        skipped_rows = source_rows - len(result)

        return AdapterResult(
            result,
            source_rows,
            len(result),
            skipped_rows,
            omission_reasons,
            warnings,
        )