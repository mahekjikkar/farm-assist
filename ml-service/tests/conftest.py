import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Tests never download models or call a paid API.
os.environ.setdefault("RETRIEVER", "sparse")
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_COMPAT_API_KEY"] = ""

from app.schemes import load_schemes  # noqa: E402


@pytest.fixture(scope="session")
def store():
    return load_schemes(ROOT / "data" / "schemes.json")
