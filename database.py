import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nba_stats.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS player_games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER,
            player_name TEXT,
            season TEXT,
            game_date TEXT,
            matchup TEXT,
            pts INTEGER,
            reb INTEGER,
            ast INTEGER,
            fg3m INTEGER,
            fg3_pct REAL,
            blk INTEGER,
            stl INTEGER,
            ft_pct REAL,
            fg_pct REAL
        )
    """)
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_player_game
        ON player_games (player_id, game_date)
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS missed_games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER,
            player_name TEXT,
            season TEXT,
            game_date TEXT,
            matchup TEXT
        )
    """)
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_missed_game
        ON missed_games (player_id, game_date)
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prop_lines (
            player_name TEXT,
            stat_field TEXT,
            game_date TEXT,
            bookmaker TEXT,
            line REAL,
            over_price REAL,
            under_price REAL,
            fetched_at TEXT,
            PRIMARY KEY (player_name, stat_field, game_date)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prop_lines_checked (
            player_name TEXT,
            game_date TEXT,
            checked_at TEXT,
            PRIMARY KEY (player_name, game_date)
        )
    """)
    conn.commit()
    conn.close()


def get_all_cached_prop_lines(player_name: str, game_date: str):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM prop_lines WHERE LOWER(player_name) = LOWER(?) AND game_date = ?",
        (player_name, game_date)
    ).fetchall()
    conn.close()
    # Same shape as odds_client's fresh lines — callers shouldn't see extra
    # DB columns (player_name, fetched_at, ...) only on the cached path.
    return {
        r["stat_field"]: {
            "bookmaker": r["bookmaker"], "line": r["line"],
            "over_price": r["over_price"], "under_price": r["under_price"],
        }
        for r in rows
    }


def was_prop_check_done(player_name: str, game_date: str) -> bool:
    """True if we already tried SharpAPI for this player today, even if it
    found nothing — lets get_prop_lines() skip re-hitting the live API for
    every request when a player simply has no lines posted."""
    conn = get_conn()
    row = conn.execute(
        "SELECT 1 FROM prop_lines_checked WHERE LOWER(player_name) = LOWER(?) AND game_date = ?",
        (player_name, game_date)
    ).fetchone()
    conn.close()
    return row is not None


def mark_prop_check_done(player_name: str, game_date: str, checked_at: str):
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO prop_lines_checked (player_name, game_date, checked_at) VALUES (?, ?, ?)",
        (player_name.lower(), game_date, checked_at)
    )
    conn.commit()
    conn.close()


def save_prop_line(player_name: str, stat_field: str, game_date: str, bookmaker: str,
                    line: float, over_price: float, under_price: float, fetched_at: str):
    conn = get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO prop_lines
            (player_name, stat_field, game_date, bookmaker, line, over_price, under_price, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (player_name.lower(), stat_field, game_date, bookmaker, line, over_price, under_price, fetched_at))
    conn.commit()
    conn.close()


def upsert_games(games: list[dict]):
    conn = get_conn()
    conn.executemany("""
        INSERT OR REPLACE INTO player_games
            (player_id, player_name, season, game_date, matchup,
             pts, reb, ast, fg3m, fg3_pct, blk, stl, ft_pct, fg_pct)
        VALUES
            (:player_id, :player_name, :season, :game_date, :matchup,
             :pts, :reb, :ast, :fg3m, :fg3_pct, :blk, :stl, :ft_pct, :fg_pct)
    """, games)
    conn.commit()
    conn.close()


def upsert_missed_games(games: list[dict]):
    conn = get_conn()
    conn.executemany("""
        INSERT OR IGNORE INTO missed_games
            (player_id, player_name, season, game_date, matchup)
        VALUES
            (:player_id, :player_name, :season, :game_date, :matchup)
    """, games)
    conn.commit()
    conn.close()


def replace_missed_games(player_id: int, season: str, games: list[dict]):
    """Replace the stored missed games for one player-season with the freshly
    computed set. A plain upsert can never REMOVE a row, so a game recorded as
    "missed" (schedule says completed, box score not yet in the gamelog) stayed
    missed forever even after the played row arrived — double-counting that
    date in game windows and triggering false injury warnings."""
    conn = get_conn()
    conn.execute(
        "DELETE FROM missed_games WHERE player_id = ? AND season = ?",
        (player_id, season)
    )
    if games:
        conn.executemany("""
            INSERT OR IGNORE INTO missed_games
                (player_id, player_name, season, game_date, matchup)
            VALUES
                (:player_id, :player_name, :season, :game_date, :matchup)
        """, games)
    conn.commit()
    conn.close()


def get_player_games(player_name: str, season: str = None):
    conn = get_conn()
    query = "SELECT * FROM player_games WHERE LOWER(player_name) = LOWER(?)"
    params = [player_name]
    if season:
        query += " AND season = ?"
        params.append(season)
    query += " ORDER BY game_date DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_missed_games(player_name: str, season: str = None):
    conn = get_conn()
    query = "SELECT * FROM missed_games WHERE LOWER(player_name) = LOWER(?)"
    params = [player_name]
    if season:
        query += " AND season = ?"
        params.append(season)
    query += " ORDER BY game_date DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_team_games(player_name: str, season: str = None):
    """Return all team games (played + missed) merged, sorted by date DESC."""
    conn = get_conn()
    params = [player_name, player_name]
    season_clause = ""
    if season:
        season_clause = "AND season = ?"
        params = [player_name, season, player_name, season]

    query = f"""
        SELECT game_date, matchup, 'played' as status FROM player_games
        WHERE LOWER(player_name) = LOWER(?) {season_clause}
        UNION ALL
        SELECT game_date, matchup, 'missed' as status FROM missed_games
        WHERE LOWER(player_name) = LOWER(?) {season_clause}
        ORDER BY game_date DESC
    """
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]
