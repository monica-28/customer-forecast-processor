from pathlib import Path
from .base import BaseAdapter
from .norevia import NOREVIAAdapter
from .veltrixa import VeltrixaAdapter
from .zenturix import ZenturixAdapter

ADAPTERS: dict[str, BaseAdapter] = {"NOREVIA": NOREVIAAdapter(), "VELTRIXA": VeltrixaAdapter(), "ZENTURIX": ZenturixAdapter()}

def get_adapter(filepath: Path | str, forced_client: str | None = None, inspect_structure: bool = True) -> BaseAdapter | None:
    path = Path(filepath)
    if forced_client:
        return ADAPTERS.get(forced_client.upper())
    adapters_by_name = [adapter for adapter in ADAPTERS.values() if adapter.can_handle(path.name)]
    if len(adapters_by_name) == 1:
        return adapters_by_name[0]
    if inspect_structure:
        adapters_by_structure = [adapter for adapter in ADAPTERS.values() if adapter.inspect(path)]
        if len(adapters_by_structure) == 1:
            return adapters_by_structure[0]
    return None

def detect_clients(filepath: Path | str) -> tuple[list[str], str]:
    path = Path(filepath)
    clients_by_name = [adapter.client_name for adapter in ADAPTERS.values() if adapter.can_handle(path.name)]
    if len(clients_by_name) == 1:
        return clients_by_name, "nombre"
    clients_by_structure = [adapter.client_name for adapter in ADAPTERS.values() if adapter.inspect(path)]
    return clients_by_structure, "estructura" if clients_by_structure else ""