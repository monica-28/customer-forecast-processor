from abc import ABC, abstractmethod
from pathlib import Path
from app.models import AdapterResult

class BaseAdapter(ABC):
    client_name: str = ""

    def can_handle(self, filename: str) -> bool:
        return self.client_name.lower() in filename.lower()

    def inspect(self, filepath: Path) -> bool:
        return False

    @abstractmethod
    def adapt(self, filepath: Path) -> AdapterResult:
        raise NotImplementedError