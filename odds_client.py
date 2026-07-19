import os
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

BASE_URL = "https://api.sharpapi.io/api/v1"
DEFAULT_SPORTSBOOK = "draftkings"  # free tier is whitelisted to draftkings + fanduel only

# Maps our internal stat_field (from app.py's STAT_FIELDS) to SharpAPI's
# market_type id. Confirmed live via api.sharpapi.io/api/v1/odds — see
# docs.sharpapi.io/en/api-reference/markets/ for the full catalog.
STAT_TO_MARKET = {
    "pts": "player_points",
    "reb": "player_rebounds",
    "ast": "player_assists",
    "fg3m": "player_made_threes",
}
MARKET_TO_STAT = {v: k for k, v in STAT_TO_MARKET.items()}


class OddsApiError(Exception):
    pass


def _get(path: str, params: dict):
    api_key = os.environ.get("SHARPAPI_KEY")
    if not api_key:
        raise OddsApiError("SHARPAPI_KEY not set in environment.")
    resp = requests.get(
        f"{BASE_URL}{path}", params=params,
        headers={"X-API-Key": api_key}, timeout=10
    )
    resp.raise_for_status()
    return resp.json()


def _player_props(player_full_name: str):
    """Raw player-prop rows for one player across all tracked stat markets, one
    row per (market, over/under, sportsbook). Deliberately omits a sportsbook
    filter — the free tier only covers DraftKings + FanDuel, and coverage per
    game is spotty (a given book may simply not have posted this player's
    props yet), so we take whichever of the two has data rather than locking
    to one and getting empty results."""
    data = _get("/odds", {
        "sport": "basketball",
        "is_player_prop": "true",
        "player_name": player_full_name,
        "market": ",".join(STAT_TO_MARKET.values()),
        "limit": 100,
    })
    return data.get("data", [])


def _is_complete(entry: dict) -> bool:
    return entry["over_price"] is not None and entry["under_price"] is not None


def find_all_player_prop_lines(player_full_name: str, bookmaker: str = None):
    """Best-effort lookup of the current prop lines across every stat we
    track. Returns {} on any failure (missing key, player not found, no props
    posted for their games) — this is a supplementary feature and must never
    break the core stats tool. bookmaker optionally pins a specific book;
    otherwise we take whichever of the free tier's two books has data."""
    try:
        rows = _player_props(player_full_name)
    except (OddsApiError, requests.RequestException, KeyError, ValueError):
        return {}

    # Group by (stat, sportsbook, line) — over/under prices from different
    # books can quote different lines, AND a single book posts multiple
    # alternate lines per market (20.5 / 25.5 / 30.5), so prices must only
    # ever pair up within the exact same quoted line.
    by_stat_book_line = {}
    for row in rows:
        stat_field = MARKET_TO_STAT.get(row.get("market_type"))
        book = row.get("sportsbook")
        if not stat_field or not book:
            continue
        if bookmaker and book != bookmaker:
            continue
        entry = by_stat_book_line.setdefault((stat_field, book, row.get("line")), {
            "bookmaker": book, "line": row.get("line"),
            "over_price": None, "under_price": None,
        })
        side = row.get("selection_type")
        if side == "over":
            entry["over_price"] = row.get("odds_american")
        elif side == "under":
            entry["under_price"] = row.get("odds_american")

    # Pick one entry per stat — prefer whichever has both sides priced.
    lines = {}
    for (stat_field, _book, _line), entry in by_stat_book_line.items():
        current = lines.get(stat_field)
        if current is None or (_is_complete(entry) and not _is_complete(current)):
            lines[stat_field] = entry
    return lines
