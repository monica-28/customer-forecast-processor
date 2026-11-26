from pathlib import Path
from app.adapters.registry import detect_clients
from app.config import IGNORED_FILENAMES, SUPPORTED_INPUT_EXTENSIONS
from app.models import FileSelection

def is_supported_input_file(path: Path | str) -> bool:
    path = Path(path)
    return path.is_file() and path.name not in IGNORED_FILENAMES and path.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS

def list_input_files(folder: Path | str) -> list[Path]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted((path for path in folder.iterdir() if is_supported_input_file(path)), key=lambda path: path.name.lower())

def verify_file(path: Path | str) -> FileSelection:
    path = Path(path)
    if not is_supported_input_file(path):
        return FileSelection(path = path, error = "Archivo inexistente o formato no compatible")
    clients, detection_method = detect_clients(path)
    if len(clients) == 1:
        return FileSelection(path = path, client = clients[0], detection = detection_method)
    return FileSelection(path = path, detection = "dudoso" if len(clients) > 1 else "no identificado")