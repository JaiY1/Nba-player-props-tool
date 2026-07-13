"""
Mock/demo game logs for real WNBA players who currently have live prop odds
via SharpAPI (odds_client.py) but no game data available through nba_api
(NBA-only). This exists ONLY to demo the "search -> show today's lines ->
click a chip -> auto stats" flow end-to-end before the NBA regular season
starts. Stats below are synthetic (not scraped real box scores) but the
PLAYERS are real people with real, currently-live odds — verified against
SharpAPI on 2026-07-12.

Do NOT mistake this for real data. Season is tagged "WNBA-DEMO" so it never
mixes with real NBA seasons in the UI's season dropdown or in the database.
"""

MOCK_SEASON = "WNBA-DEMO"

# Negative player_ids so they can never collide with real nba_api player IDs.
_MOCK_GAMES = {
    "sonia citron": {
        "player_id": -1001,
        "team": "WAS",
        "games": [
            ("2026-05-16", "NYL", 9, 3, 2, 1, 0, 1, 0.750, 0.400),
            ("2026-05-20", "CHI", 12, 4, 3, 2, 1, 0, 0.667, 0.429),
            ("2026-05-24", "LVA", 7, 2, 1, 0, 0, 2, 1.000, 0.286),
            ("2026-05-28", "IND", 14, 5, 4, 2, 0, 1, 0.800, 0.500),
            ("2026-06-02", "MIN", 10, 3, 2, 1, 1, 0, 0.667, 0.375),
            ("2026-06-06", "ATL", 16, 6, 3, 3, 0, 2, 0.750, 0.462),
            ("2026-06-10", "DAL", 8, 2, 2, 0, 0, 1, 0.500, 0.333),
            ("2026-06-14", "CON", 13, 4, 5, 2, 1, 1, 0.833, 0.444),
            ("2026-06-19", "PHX", 11, 3, 3, 1, 0, 0, 0.600, 0.400),
            ("2026-06-24", "GSV", 15, 5, 2, 2, 1, 1, 0.900, 0.467),
            ("2026-06-29", "NYL", 9, 3, 4, 1, 0, 2, 0.667, 0.353),
            ("2026-07-04", "SEA", 17, 6, 3, 3, 0, 1, 0.833, 0.500),
        ],
    },
    "flau'jae johnson": {
        "player_id": -1002,
        "team": "WAS",
        "games": [
            ("2026-05-16", "NYL", 11, 4, 2, 1, 0, 1, 0.667, 0.375),
            ("2026-05-20", "CHI", 8, 3, 3, 0, 1, 2, 0.500, 0.286),
            ("2026-05-24", "LVA", 14, 5, 4, 1, 0, 1, 0.750, 0.417),
            ("2026-05-28", "IND", 10, 6, 2, 0, 1, 0, 0.600, 0.333),
            ("2026-06-02", "MIN", 13, 4, 5, 2, 0, 2, 0.800, 0.421),
            ("2026-06-06", "ATL", 9, 3, 3, 1, 0, 1, 0.667, 0.300),
            ("2026-06-10", "DAL", 16, 7, 3, 1, 1, 0, 0.700, 0.471),
            ("2026-06-14", "CON", 12, 5, 4, 0, 0, 1, 0.750, 0.400),
            ("2026-06-19", "PHX", 7, 3, 2, 0, 0, 2, 0.500, 0.250),
            ("2026-06-24", "GSV", 15, 6, 3, 2, 1, 1, 0.833, 0.444),
            ("2026-06-29", "NYL", 11, 4, 5, 1, 0, 0, 0.667, 0.385),
            ("2026-07-04", "SEA", 14, 5, 4, 1, 1, 1, 0.750, 0.412),
        ],
    },
    "natisha hiedeman": {
        "player_id": -1003,
        "team": "SEA",
        "games": [
            ("2026-05-17", "LVA", 8, 2, 4, 1, 0, 1, 1.000, 0.364),
            ("2026-05-21", "PHX", 11, 1, 5, 2, 0, 0, 0.833, 0.417),
            ("2026-05-25", "MIN", 6, 2, 3, 0, 0, 1, 0.667, 0.250),
            ("2026-05-29", "DAL", 13, 3, 6, 3, 0, 2, 0.750, 0.500),
            ("2026-06-03", "CHI", 9, 1, 4, 1, 0, 1, 1.000, 0.360),
            ("2026-06-07", "IND", 7, 2, 3, 0, 1, 0, 0.500, 0.286),
            ("2026-06-11", "ATL", 14, 2, 5, 3, 0, 1, 0.800, 0.538),
            ("2026-06-15", "CON", 10, 1, 4, 1, 0, 2, 0.667, 0.400),
            ("2026-06-20", "GSV", 8, 3, 3, 1, 0, 0, 1.000, 0.333),
            ("2026-06-25", "NYL", 12, 2, 6, 2, 0, 1, 0.750, 0.429),
            ("2026-06-30", "LVA", 9, 1, 4, 1, 0, 1, 0.667, 0.360),
            ("2026-07-04", "WAS", 11, 2, 5, 2, 1, 0, 0.833, 0.407),
        ],
    },
}


def mock_player_names():
    """Display names, for matching against a user's search input."""
    return {
        "sonia citron": "Sonia Citron",
        "flau'jae johnson": "Flau'jae Johnson",
        "natisha hiedeman": "Natisha Hiedeman",
    }


def find_mock_player(name: str):
    """Case-insensitive lookup. Returns the canonical display name or None."""
    return mock_player_names().get(name.strip().lower())


def seed_mock_data(upsert_games):
    """Idempotent seed — safe to call on every app startup. Takes
    database.upsert_games as a parameter to avoid a circular import."""
    for key, info in _MOCK_GAMES.items():
        display_name = mock_player_names()[key]
        rows = []
        for game_date, opp, pts, reb, ast, fg3m, blk, stl, ft_pct, fg_pct in info["games"]:
            rows.append({
                "player_id": info["player_id"],
                "player_name": display_name,
                "season": MOCK_SEASON,
                "game_date": game_date,
                "matchup": f"{info['team']} vs. {opp}",
                "pts": pts, "reb": reb, "ast": ast, "fg3m": fg3m,
                "fg3_pct": 0.35,
                "blk": blk, "stl": stl, "ft_pct": ft_pct, "fg_pct": fg_pct,
            })
        upsert_games(rows)
