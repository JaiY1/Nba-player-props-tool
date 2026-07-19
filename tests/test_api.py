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
