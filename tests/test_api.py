"""Route-level tests against the seeded mock WNBA dataset (no network)."""


def test_search_mock_player(client):
    r = client.post("/api/search", json={"player": "sonia citron", "season": "2025-26"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["season"] == "WNBA-DEMO"
    assert data["games_loaded"] > 0


def test_ask_counting_stat(client):
    r = client.post("/api/ask", json={
        "player": "sonia citron", "question": "how often does she score 10+ points",
        "season": "2025-26", "last_n": 0,
    })
    assert r.status_code == 200
    data = r.get_json()
    s = data["stats"]
    assert s["threshold"] == 10
    assert 0 < s["games_above"] <= s["games_counted"]
    assert data["games"], "game log should be populated"


def test_ask_pct_threshold_normalized(client):
    # Regression: pct values are stored as fractions; "over 70" used to always
    # answer 0%. The display threshold stays 70; comparison uses 0.70.
    r = client.post("/api/ask", json={
        "player": "sonia citron", "question": "free throw percentage over 70",
        "season": "2025-26", "last_n": 0,
    })
    assert r.status_code == 200
    s = r.get_json()["stats"]
    assert s["threshold"] == 70
    assert s["threshold_cmp"] == 0.70
    assert s["games_above"] > 0, "fraction-stored pct games must count against a percent question"


def test_ask_unknown_stat_400(client):
    r = client.post("/api/ask", json={
        "player": "sonia citron", "question": "is she clutch", "season": "2025-26",
    })
    assert r.status_code == 400


def test_ask_unloaded_player_404(client):
    r = client.post("/api/ask", json={
        "player": "nobody at all", "question": "points", "season": "2025-26",
    })
    assert r.status_code == 404


def test_search_bad_body_is_400_not_500(client):
    # Regression: a JSON null body / non-string player used to raise inside the
    # route (AttributeError on .get/.strip) and return a 500.
    for body in ("null", '{"player": 123}', '["x"]'):
        r = client.post("/api/search", data=body, content_type="application/json")
        assert r.status_code == 400, body


def test_ask_non_string_question_is_400(client):
    r = client.post("/api/ask", json={"player": "sonia citron", "question": None})
    assert r.status_code == 400


def test_search_rejects_malformed_season(client):
    r = client.post("/api/search", json={"player": "some real player", "season": "garbage"})
    assert r.status_code == 400


def test_search_upstream_failure_is_502(client, monkeypatch):
    import app as app_module

    def boom(*a, **k):
        raise RuntimeError("ESPN down")
    monkeypatch.setattr(app_module, "fetch_and_store", boom)
    r = client.post("/api/search", json={"player": "some real player", "season": "2025-26"})
    assert r.status_code == 502
    assert "error" in r.get_json()
