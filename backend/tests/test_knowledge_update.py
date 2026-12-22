from pathlib import Path
import csv
import json

def test_enhanced_knowledge_contract():
    root = Path(__file__).resolve().parents[2]
    records_path = root / "knowledge" / "records.json"
    rows = json.loads(records_path.read_text(encoding="utf-8-sig"))
    assert len(rows) == 150
    assert len({r["id"] for r in rows}) == 150
    assert all(r["source_url"].startswith("https://") and r["source_reference"] for r in rows)
    assert all(r["summary"][lang] != r["definition"][lang] for r in rows for lang in ("ja","en"))
    assert all(r[field][lang] for r in rows for field in ("title","summary","definition","historical_context","interpretation","application","limitations","evidence_notes") for lang in ("ja","en"))
    assert sorted(p.name for p in records_path.parent.glob("*.json")) == ["records.json"]
    with (root / "docs" / "reference-sources.csv").open(encoding="utf-8-sig", newline="") as f:
        register = list(csv.DictReader(f))
    assert {r["id"] for r in register} == {r["id"] for r in rows}
    assert all(r["id"].startswith("public.") for r in rows)
if __name__ == "__main__":
    test_enhanced_knowledge_contract()
    print("Knowledge contract passed")
