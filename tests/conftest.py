"""Make python/ importable and give common.py dummy database settings, so the tests never need a real database."""

import os
import sys
from pathlib import Path

for name, value in {
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "POSTGRES_DB": "test",
    "DB_HOST": "localhost",
    "DB_PORT": "5432",
}.items():
    os.environ.setdefault(name, value)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))