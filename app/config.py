import os
import sys
from pathlib import Path


def get_base_dir() -> Path:
    """
    Devuelve la carpeta principal de la aplicación.

    - Durante el desarrollo: carpeta raíz del proyecto.
    - Como ejecutable: carpeta donde se encuentra el .exe.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parent.parent


BASE_DIR = get_base_dir()

DATA_DIR = BASE_DIR / "data"
DOWNLOADS_DIR = DATA_DIR / "downloads"
HISTORICAL_DIR = DATA_DIR / "historical"
PROCESSED_DIR = DATA_DIR / "processed"
FORECAST_HISTORY_DIR = DATA_DIR / "previsiones"

MASTER_FILE = DATA_DIR / "Maestro_Previsiones.xlsx"
OUTPUT_FILE = PROCESSED_DIR / "importar_erp_previsiones.xlsx"
FORECAST_REPORT_FILE = PROCESSED_DIR / "report_forecast_changes.xlsx"
FORECAST_HISTORY_FILE = FORECAST_HISTORY_DIR / "forecast_history.csv"
FORECAST_ACCURACY_FILE = PROCESSED_DIR / "forecast_accuracy.xlsx"
FORECAST_ACCURACY_HISTORY_FILE = FORECAST_HISTORY_DIR / "forecast_accuracy_history.csv"
UPCOMING_SALES_FILE = PROCESSED_DIR / "upcoming_sales.xlsx"
DELIVERY_NOTES_FILE = PROCESSED_DIR / "delivery_notes.xlsx"
NOREVIA_DELIVERY_NOTES_FILE = DATA_DIR / "Transportes y notificaciones.csv"

SUPPORTED_INPUT_EXTENSIONS = {".csv", ".xls", ".xlsx"}

IGNORED_FILENAMES = {
    ".gitkeep",
    MASTER_FILE.name,
    OUTPUT_FILE.name,
    FORECAST_REPORT_FILE.name,
    UPCOMING_SALES_FILE.name,
    NOREVIA_DELIVERY_NOTES_FILE.name,
}

EMAIL_SENDER = os.getenv("FORECAST_EMAIL_SENDER", "")
EMAIL_RECIPIENTS: list[str] = []


def ensure_directories() -> None:
    """Crea las carpetas de trabajo si todavía no existen."""
    for directory in (
        DATA_DIR,
        DOWNLOADS_DIR,
        HISTORICAL_DIR,
        FORECAST_HISTORY_DIR,
        PROCESSED_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)