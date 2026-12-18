from app.core import records, search, prompt

def test_public_records():
    rows = records()
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        for field in ("title", "summary", "definition", "historical_context", "interpretation", "application", "limitations"):
            assert all(r[field].get(lang) for lang in ("ja", "en"))
        assert r["source_url"].startswith("https://") and r["source_reference"]

def test_public_search():
    for query, expected in [("論語 学び", "public.analects-study"), ("老子 水", "public.tao-water"),
                            ("Ecclesiastes", "public.ecclesiastes-time")]:
        assert search(query)[0]["id"] == expected
        assert expected in prompt(query)
