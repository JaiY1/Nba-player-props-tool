import requests
from database import upsert_games, replace_missed_games

# Unofficial JSON endpoints behind espn.com's own site (no key required). Used
# instead of nba_api/stats.nba.com because NBA.com blocklists cloud/datacenter
# IP ranges (Render, AWS, Heroku, etc.) — see nba_client's git history for the
# 500s that caused. ESPN's site API is a different backend, not subject to
# that block. It's undocumented and could change without notice, same risk
# category nba_api itself carried.
SEARCH_URL = "https://site.web.api.espn.com/apis/search/v2"
GAMELOG_URL = "https://site.api.espn.com/apis/common/v3/sports/basketball/{sport}/athletes/{id}/gamelog"
TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/{sport}/teams"
TEAM_SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/{sport}/teams/{team_id}/schedule"

REQUEST_TIMEOUT = 12  # comfortably under gunicorn's worker timeout (see Procfile)

# WNBA seasons are labeled by a single year ("WNBA-2026"), NBA seasons span
# two ("2025-26") — that prefix is how we tell live WNBA searches apart from
# NBA ones. "WNBA-DEMO" (the synthetic mock dataset) never reaches this
# module — app.py intercepts and short-circuits it before calling here.
WNBA_SEASON_PREFIX = "WNBA-"

# Each league's current/live season. Used as the fallback target when a search
# lands on a player from the league that wasn't selected (see fetch_and_store).
# Kept in sync with the season options in templates/index.html.
LIVE_NBA_SEASON = "2025-26"
LIVE_WNBA_SEASON = "WNBA-2026"

_TEAM_ID_BY_ABBREV = {}  # sport -> {abbrev: espn team id}


def _sport_for_season(season: str) -> str:
    return "wnba" if season.startswith(WNBA_SEASON_PREFIX) else "nba"


def _season_to_espn_year(season: str, sport: str) -> int:
    """NBA: '2025-26' -> 2026 (ESPN keys by ending year).
    WNBA: 'WNBA-2026' -> 2026 (single-year season)."""
    if sport == "wnba":
        return int(season[len(WNBA_SEASON_PREFIX):])
    return int(season.split("-")[0]) + 1


def find_player(name: str, preferred_sport: str = "nba"):
    """Look up a player by name via ESPN's site search across both basketball
    leagues in a single request. Prefers a match in preferred_sport; if the
    player only exists in the other league, returns that one instead (the
    cross-league fallback that lets a WNBA player resolve while an NBA season
    is selected, and vice versa).

    Returns (player, sport) where player is {"id": ..., "full_name": ...},
    or (None, None) if no basketball player matched."""
    resp = requests.get(SEARCH_URL, params={"query": name, "limit": 5}, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()

    fallback = None  # first match in the non-preferred league, if any
    for group in data.get("results", []):
        if group.get("type") != "player":
            continue
        for item in group.get("contents", []):
            slug = item.get("defaultLeagueSlug")
            if item.get("sport") != "basketball" or slug not in ("nba", "wnba"):
                continue
            uid = item.get("uid", "")
            athlete_id = uid.split("a:")[-1] if "a:" in uid else None
            if not athlete_id or not athlete_id.isdigit():
                continue
            player = {"id": athlete_id, "full_name": item["displayName"]}
            if slug == preferred_sport:
                return player, slug
            if fallback is None:
                fallback = (player, slug)
    if fallback:
        return fallback
    return None, None


def suggest_players(query: str, limit: int = 10):
    """Autocomplete source for the search box, backed by the same ESPN search
    endpoint as find_player so NBA and WNBA names both surface as you type."""
    resp = requests.get(SEARCH_URL, params={"query": query, "limit": limit}, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()

    names = []
    for group in data.get("results", []):
        if group.get("type") != "player":
            continue
        for item in group.get("contents", []):
            if item.get("sport") != "basketball" or item.get("defaultLeagueSlug") not in ("nba", "wnba"):
                continue
            name = item.get("displayName")
            if name and name not in names:
                names.append(name)
    return names[:limit]


def _load_team_ids(sport: str):
    if sport in _TEAM_ID_BY_ABBREV:
        return
    resp = requests.get(TEAMS_URL.format(sport=sport), timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    teams = resp.json()["sports"][0]["leagues"][0]["teams"]
    _TEAM_ID_BY_ABBREV[sport] = {t["team"]["abbreviation"]: t["team"]["id"] for t in teams}


def get_team_id(abbreviation: str, sport: str = "nba"):
    _load_team_ids(sport)
    return _TEAM_ID_BY_ABBREV[sport].get(abbreviation)


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _regular_season_events(gamelog: dict):
    """Flatten ESPN's seasonTypes -> categories(months) -> events structure
    down to just the Regular Season events, matched up with their metadata
    from the top-level events dict."""
    events_meta = gamelog.get("events", {})
    names = gamelog.get("names", [])
    idx = {n: i for i, n in enumerate(names)}
    required = ["points", "totalRebounds", "assists", "blocks", "steals",
                "threePointFieldGoalsMade-threePointFieldGoalsAttempted",
                "threePointPct", "freeThrowPct", "fieldGoalPct"]
    if not all(r in idx for r in required):
        return [], idx

    rows = []
    for season_type in gamelog.get("seasonTypes", []):
        if "Regular Season" not in season_type.get("displayName", ""):
            continue
        for category in season_type.get("categories", []):
            for event in category.get("events", []):
                meta = events_meta.get(event.get("eventId"))
                if meta:
                    rows.append((meta, event["stats"]))
    return rows, idx


def _current_stint(games_desc: list):
    """Given a player's games sorted date-DESC, return (team_abbrev, cutoff):
    the team from their most recent game, and — if they changed teams during
    the season — the date their current-team stint began (None if they've been
    on one team all season). Extracted from fetch_and_store so the trade
    windowing is unit-testable."""
    team_abbrev = games_desc[0]["matchup"].split()[0]
    traded = any(g["matchup"].split()[0] != team_abbrev for g in games_desc)
    cutoff = None
    if traded:
        cutoff = games_desc[0]["game_date"]
        for g in games_desc:
            if g["matchup"].split()[0] != team_abbrev:
                break
            cutoff = g["game_date"]
    return team_abbrev, cutoff


def fetch_and_store(player_name: str, season: str = "2025-26"):
    """Returns (full_name, effective_season, error). effective_season may
    differ from the requested season when the player belongs to the league
    that wasn't selected — the caller should use the returned value so the UI
    and stored rows reflect the league actually loaded."""
    preferred_sport = _sport_for_season(season)
    player, sport = find_player(player_name, preferred_sport=preferred_sport)
    if not player:
        return None, season, f"Player '{player_name}' not found."

    # Cross-league fallback: the player is in the other league, so switch to
    # that league's live season instead of the (mismatched) selected one.
    if sport != preferred_sport:
        season = LIVE_WNBA_SEASON if sport == "wnba" else LIVE_NBA_SEASON

    espn_season = _season_to_espn_year(season, sport)
    try:
        resp = requests.get(
            GAMELOG_URL.format(sport=sport, id=player["id"]),
            params={"season": espn_season},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        gamelog = resp.json()
    except Exception:
        return None, season, (
            "Couldn't reach the stats API right now. Try again in a bit, or "
            "use the WNBA demo dataset in the meantime."
        )

    rows, idx = _regular_season_events(gamelog)
    if not rows:
        return player["full_name"], season, "No game data found for this season."

    games = []
    played_dates = set()
    for meta, stats in rows:
        iso_date = meta["gameDate"][:10]
        played_dates.add(iso_date)
        team_abbrev = meta["team"]["abbreviation"]
        opp_abbrev = meta["opponent"]["abbreviation"]
        matchup = f"{team_abbrev} {meta['atVs']} {opp_abbrev}"

        fg3_field = stats[idx["threePointFieldGoalsMade-threePointFieldGoalsAttempted"]]
        fg3_made = int(fg3_field.split("-")[0]) if fg3_field and "-" in fg3_field else 0

        games.append({
            "player_id": int(player["id"]),
            "player_name": player["full_name"],
            "season": season,
            "game_date": iso_date,
            "matchup": matchup,
            "pts": int(_num(stats[idx["points"]])),
            "reb": int(_num(stats[idx["totalRebounds"]])),
            "ast": int(_num(stats[idx["assists"]])),
            "fg3m": fg3_made,
            "fg3_pct": _num(stats[idx["threePointPct"]]) / 100,
            "blk": int(_num(stats[idx["blocks"]])),
            "stl": int(_num(stats[idx["steals"]])),
            "ft_pct": _num(stats[idx["freeThrowPct"]]) / 100,
            "fg_pct": _num(stats[idx["fieldGoalPct"]]) / 100,
        })

    upsert_games(games)

    # Determine the player's current team (most recent game) and, if they
    # were traded mid-season, the date their current stint started — earlier
    # schedule slots belong to a team they weren't on and would otherwise
    # show up as false "missed" games.
    games_desc = sorted(games, key=lambda g: g["game_date"], reverse=True)
    team_abbrev, cutoff = _current_stint(games_desc)

    try:
        team_id = get_team_id(team_abbrev, sport=sport)
        schedule = None
        if team_id:
            resp = requests.get(
                TEAM_SCHEDULE_URL.format(sport=sport, team_id=team_id),
                params={"season": espn_season, "seasontype": 2},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            schedule = resp.json()
    except Exception:
        # Missed-game tracking is supplementary — the player's own game log
        # above already saved successfully, so don't fail the whole search
        # over this secondary lookup.
        schedule = None

    # Only rebuild missed games when the schedule fetch succeeded — replacing
    # with an empty set on a failed fetch would wipe known-good rows.
    if schedule is None:
        return player["full_name"], season, None

    missed = []
    for event in schedule.get("events", []):
        competition = event["competitions"][0]
        status = competition.get("status", {}).get("type", {})
        if not status.get("completed"):
            continue
        iso_date = event["date"][:10]
        if iso_date in played_dates or (cutoff and iso_date < cutoff):
            continue

        competitors = competition["competitors"]
        home = next(c for c in competitors if c["homeAway"] == "home")
        away = next(c for c in competitors if c["homeAway"] == "away")
        if home["team"]["abbreviation"] == team_abbrev:
            matchup = f"{team_abbrev} vs {away['team']['abbreviation']}"
        else:
            matchup = f"{team_abbrev} @ {home['team']['abbreviation']}"

        missed.append({
            "player_id": int(player["id"]),
            "player_name": player["full_name"],
            "season": season,
            "game_date": iso_date,
            "matchup": matchup,
        })
    replace_missed_games(int(player["id"]), season, missed)

    return player["full_name"], season, None
