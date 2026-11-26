
from pathlib import Path
import pandas as pd


DELIVERY_COLUMNS = [
    "Material",
    "Descripción de Material",
    "Cantidad de entrega",
    "Pedido de compras",
    "Fecha de recogida",
    "Fecha de llegada",
    "Número de Planta",
    "Planta",
    "Entrega externa",
    "Envío",
]

DATE_COLUMNS = [
    "Fecha de recogida",
    "Fecha de llegada",
]


def load_norevia_delivery_notes(file_path: Path | str) -> pd.DataFrame:
    file_path = Path(file_path)

    # Leer CSV conservando los identificadores como texto
    df = pd.read_csv(
        file_path,
        sep=";",
        dtype=str,
        encoding="utf-8-sig"
    )

    df.columns = [
        str(column).strip().replace("\ufeff", "")
        for column in df.columns
    ]

    # Comprobar columnas obligatorias
    missing = set(DELIVERY_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            "Faltan columnas en el archivo de entregas NOREVIA: "
            + ", ".join(sorted(missing))
        )

    df = df[DELIVERY_COLUMNS].copy()

    # Normalizar identificador de envío
    df["Envío"] = df["Envío"].astype("string").str.strip()

    # Convertir fechas dd.mm.aaaa a datetime
    for column in DATE_COLUMNS:
        df[column] = pd.to_datetime(
            df[column],
            format="%d.%m.%Y",
            errors="coerce"
        )

        # Comprobar fechas diferentes en un mismo envío
        distinct_dates = df.groupby("Envío")[column].nunique()
        conflicting = distinct_dates[distinct_dates > 1]

        if not conflicting.empty:
            raise ValueError(
                f"Varias fechas diferentes en '{column}' "
                f"para los envíos: "
                f"{', '.join(conflicting.index.astype(str))}"
            )

        # Aplicar fecha de cabecera a todas las líneas
        df[column] = (
            df.groupby("Envío")[column]
            .transform("first")
        )

    # Convertir cantidades con formato europeo
    df["Cantidad de entrega"] = pd.to_numeric(
        df["Cantidad de entrega"]
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False),
        errors="coerce"
    )

    # Eliminar cantidades nulas o iguales a cero
    df = df.loc[
        df["Cantidad de entrega"].notna()
        & df["Cantidad de entrega"].ne(0)
    ].copy()

    return df.reset_index(drop=True)
