from nba_api.stats.static import players, teams
from nba_api.stats.endpoints import playergamelog, teamgamelog
from database import upsert_games, upsert_missed_games
from datetime import datetime
import time


def to_iso(date_str: str) -> str:
    """Convert 'Mar 23, 2026' -> '2026-03-23' for proper sorting/comparison."""
    return datetime.strptime(date_str, "%b %d, %Y").strftime("%Y-%m-%d")


def find_player(name: str):
    matches = players.find_players_by_full_name(name)
    if not matches:
        all_players = players.get_players()
        matches = [p for p in all_players if name.lower() in p["full_name"].lower()]
    return matches[0] if matches else None


def get_team_id(abbreviation: str):
    match = teams.find_team_by_abbreviation(abbreviation)
    return match["id"] if match else None


def fetch_and_store(player_name: str, season: str = "2025-26"):
    player = find_player(player_name)
    if not player:
        return None, f"Player '{player_name}' not found."

    time.sleep(0.6)
    try:
        log = playergamelog.PlayerGameLog(
            player_id=player["id"],
            season=season,
            season_type_all_star="Regular Season",
            timeout=15,
        )
        df = log.get_data_frames()[0]
    except Exception:
        # Covers both network failures (RequestException/Timeout) and NBA.com
        # blocking cloud IPs with a non-JSON/error body instead of a proper
        # HTTP error — nba_api then raises JSONDecodeError/KeyError deep
        # inside its own parsing, not a requests exception.
        return None, (
            "Couldn't reach NBA.com's stats API right now (it sometimes blocks "
            "requests from cloud hosting providers). Try again in a bit, or use "
            "the WNBA demo dataset in the meantime."
        )

    if df.empty:
        return player["full_name"], "No game data found for this season."

    # Player's team abbreviation is always first 3 chars of MATCHUP
    team_abbrev = df.iloc[0]["MATCHUP"][:3]
    team_id = get_team_id(team_abbrev)

    games = []
    played_dates = set()
    for _, row in df.iterrows():
        iso_date = to_iso(row["GAME_DATE"])
        played_dates.add(iso_date)
        games.append({
            "player_id": player["id"],
            "player_name": player["full_name"],
            "season": season,
            "game_date": iso_date,
            "matchup": row["MATCHUP"],
            "pts": int(row["PTS"]),
            "reb": int(row["REB"]),
            "ast": int(row["AST"]),
            "fg3m": int(row["FG3M"]),
            "fg3_pct": float(row["FG3_PCT"]) if row["FG3_PCT"] else 0.0,
            "blk": int(row["BLK"]),
            "stl": int(row["STL"]),
            "ft_pct": float(row["FT_PCT"]) if row["FT_PCT"] else 0.0,
            "fg_pct": float(row["FG_PCT"]) if row["FG_PCT"] else 0.0,
        })

    upsert_games(games)

    # Fetch team schedule to find missed games
    if team_id:
        # If the player was traded mid-season, only count games from the start of
        # their current stint with this team — earlier schedule slots (including a
        # prior stint with the same team, if re-traded back) belong to a team they
        # weren't on and would show up as false "missed" games
        traded = any(g["matchup"][:3] != team_abbrev for g in games)
        cutoff = None
        if traded:
            games_desc = sorted(games, key=lambda g: g["game_date"], reverse=True)
            cutoff = games_desc[0]["game_date"]
            for g in games_desc:
                if g["matchup"][:3] != team_abbrev:
                    break
                cutoff = g["game_date"]

        time.sleep(0.6)
        try:
            team_log = teamgamelog.TeamGameLog(team_id=team_id, season=season, timeout=15)
            team_df = team_log.get_data_frames()[0]
        except Exception:
            # Missed-game tracking is supplementary — the player's own game
            # log above already saved successfully, so don't fail the whole
            # search over this secondary lookup.
            team_df = None

        missed = []
        for _, row in (team_df.iterrows() if team_df is not None else []):
            iso_date = to_iso(row["GAME_DATE"])
            if iso_date not in played_dates and (cutoff is None or iso_date >= cutoff):
                missed.append({
                    "player_id": player["id"],
                    "player_name": player["full_name"],
                    "season": season,
                    "game_date": iso_date,
                    "matchup": row["MATCHUP"],
                })
        upsert_missed_games(missed)

    return player["full_name"], None
