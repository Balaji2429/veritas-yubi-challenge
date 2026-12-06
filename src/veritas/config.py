import os
from pathlib import Path

_default_data_dir = Path.home() / ".veritas"
DB_PATH = Path(os.getenv("VERITAS_DB_PATH", str(_default_data_dir / "veritas.db")))
MAX_TURNS = int(os.getenv("VERITAS_MAX_TURNS", "500"))
MAX_TEXT_LENGTH = int(os.getenv("VERITAS_MAX_TEXT_LENGTH", "10000"))
