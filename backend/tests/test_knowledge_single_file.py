import json
from pathlib import Path

from app.core import records


def test_knowledge_uses_single_file():
    folder = Path(__file__).resolve().parents[2] / "knowledge"
    assert [p.name for p in folder.glob("*.json")] == ["records.json"]
    assert records() == json.loads((folder / "records.json").read_text(encoding="utf-8"))
