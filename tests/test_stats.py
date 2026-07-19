"""Unit tests for the pure stats/parsing logic and the missed-games store."""
import database
from app import parse_question, compute_stats, split_window, _opponent
from nba_client import _current_stint


# --- parse_question ---

def test_parse_basic_stat_no_threshold():
    assert parse_question("how many points does he average") == ("pts", None)


def test_parse_threshold_with_game_window_digits_stripped():
    # "10" from "last 10 games" must not be mistaken for the threshold
    stat, th = parse_question("how often does he score 25+ points in the last 10 games")
    assert stat == "pts" and th == 25.0


def test_parse_ast_does_not_match_inside_last():
    # "ast" as a bare substring lives inside "last"/"least" — whole-word only
    stat, th = parse_question("at least 2 threes in the last 5 games")
    assert stat == "fg3m" and th == 2.0


def test_parse_assists_whole_word():
    stat, th = parse_question("has he had 5 assists in the past 3 games")
    assert stat == "ast" and th == 5.0


def test_parse_pct_stat():
    stat, th = parse_question("field goal percentage over 50")
    assert stat == "fg_pct" and th == 50.0


def test_parse_unknown_stat():
    stat, th = parse_question("is he any good")
    assert stat is None


def test_parse_decimal_threshold():
    stat, th = parse_question("over 25.5 pts")
    assert stat == "pts" and th == 25.5


# --- compute_stats ---

def _games(vals, field="pts"):
    return [{field: v} for v in vals]


def test_compute_stats_average_and_extremes():
    s = compute_stats(_games([10, 20, 30]), "pts")
    assert s["average"] == 20 and s["max"] == 30 and s["min"] == 10
    assert s["total_games"] == 3 and s["games_counted"] == 3


def test_compute_stats_none_values_excluded_from_denominator():
    s = compute_stats(_games([10, None, 30]), "pts", threshold=20)
    assert s["games_counted"] == 2
    assert s["games_above"] == 1
    assert s["frequency_pct"] == 50.0


def test_compute_stats_threshold_boundary_inclusive():
    s = compute_stats(_games([25, 24.9]), "pts", threshold=25)
    assert s["games_above"] == 1


def test_compute_stats_empty():
    assert compute_stats([], "pts") == {}


def test_compute_stats_fraction_threshold_for_pct():
    # Values stored as fractions; comparison threshold must also be a fraction
    s = compute_stats(_games([0.5, 0.4, 0.47], field="fg_pct"), "fg_pct", threshold=0.45)
    assert s["games_above"] == 2


# --- split_window ---

def test_split_window_played_and_missed():
    team_games = [
        {"game_date": "2026-01-05", "status": "played"},
        {"game_date": "2026-01-03", "status": "missed"},
        {"game_date": "2026-01-01", "status": "played"},
        {"game_date": "2025-12-30", "status": "played"},
    ]
    played, missed = split_window(team_games, 3)
    assert played == {"2026-01-05", "2026-01-01"}
    assert [m["game_date"] for m in missed] == ["2026-01-03"]


def test_split_window_zero_means_all():
    team_games = [{"game_date": "2026-01-01", "status": "played"}]
    played, missed = split_window(team_games, 0)
    assert played == {"2026-01-01"} and missed == []


# --- _opponent ---

def test_opponent_handles_both_matchup_formats():
    assert _opponent("LAL @ POR") == "POR"
    assert _opponent("WAS vs. NYL") == "NYL"
    assert _opponent("") == ""


# --- trade-cutoff windowing ---

def _g(date, team):
    return {"game_date": date, "matchup": f"{team} @ OPP"}


def test_stint_single_team_no_cutoff():
    games = [_g("2026-01-05", "LAL"), _g("2026-01-03", "LAL"), _g("2026-01-01", "LAL")]
    assert _current_stint(games) == ("LAL", None)


def test_stint_traded_once():
    # Newest first: two games with new team, older games with old team
    games = [_g("2026-02-05", "MIA"), _g("2026-02-01", "MIA"),
             _g("2026-01-05", "LAL"), _g("2026-01-01", "LAL")]
    team, cutoff = _current_stint(games)
    assert team == "MIA" and cutoff == "2026-02-01"


def test_stint_traded_and_returned():
    # A -> B -> back to A: cutoff must be the start of the NEWEST A stint,
    # not the season-opening A stint
    games = [_g("2026-03-05", "LAL"), _g("2026-03-01", "LAL"),
             _g("2026-02-01", "MIA"),
             _g("2026-01-01", "LAL")]
    team, cutoff = _current_stint(games)
    assert team == "LAL" and cutoff == "2026-03-01"


def test_stint_single_game_on_new_team():
    games = [_g("2026-02-01", "MIA"), _g("2026-01-05", "LAL")]
    team, cutoff = _current_stint(games)
    assert team == "MIA" and cutoff == "2026-02-01"


# --- missed-games replacement (regression for the phantom-missed bug) ---

def test_replace_missed_games_clears_stale_rows():
    database.init_db()
    m = {"player_id": 999, "player_name": "Test P", "season": "S",
         "game_date": "2026-01-01", "matchup": "AAA @ BBB"}
    database.replace_missed_games(999, "S", [m])
    assert len(database.get_missed_games("Test P", "S")) == 1
    # Next fetch: that game's box score arrived — fresh set omits it
    database.replace_missed_games(999, "S", [])
    assert database.get_missed_games("Test P", "S") == []
