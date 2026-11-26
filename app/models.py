from dataclasses import dataclass, field
from pathlib import Path
import pandas as pd

@dataclass
class AdapterResult:
    dataframe: pd.DataFrame
    source_rows: int
    adapted_rows: int
    skipped_rows: int
    omission_reasons: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    next_week_forecast: pd.DataFrame | None = None

@dataclass
class FileSelection:
    path: Path
    client: str | None = None
    plant: str | None = None
    detection: str = ""
    omitted: bool = False
    error: str | None = None

@dataclass
class FileProcessResult:
    path: Path
    client: str | None
    success: bool = False
    source_rows: int = 0
    adapted_rows: int = 0
    mapped_rows: int = 0
    skipped_rows: int = 0
    unmapped_rows: int = 0
    omission_reasons: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def total_omitted_rows(self) -> int:
        return self.skipped_rows + self.unmapped_rows

@dataclass
class PipelineResult:
    success: bool = False
    output_file: Path | None = None
    file_results: list[FileProcessResult] = field(default_factory=list)
    header_records: int = 0
    final_line_records: int = 0
    archived_files: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def processed_files(self) -> list[Path]:
        return [result.path for result in self.file_results if result.success]