# NBA Stats Tool

Ask natural-language questions about an NBA player's season stats and get a
straight answer — averages, highs/lows, and how often they clear a threshold
you name.

**Example:** "How often does he hit 3+ threes in the last 10 games?" →
_"He hit 3.0+ 3-pointers made in 6 of 10 games (60.0% of the time)."_

## How it works

1. Search a player — pulls their game log for the season from the `nba_api`
   stats API and caches it in SQLite.
2. Ask a question in plain English. The parser figures out which stat you
   mean (points, rebounds, assists, 3PT%, etc.) and any threshold number,
   while correctly ignoring digits embedded in phrases like "last 10 games."
3. Optionally scope to a game window (e.g. last 10 games) — this uses the
   team's schedule to detect games the player missed (DNP/injury) so the
   denominator isn't silently wrong.
4. Handles mid-season trades — only counts games from the player's current
   stint with a team.
5. Click "Show Today's Lines" to pull real sportsbook prop lines (points,
   rebounds, assists, 3-pointers) for that player and auto-run the hit-rate
   comparison against whichever one you click.

## Stack

- Flask + SQLite (`database.py`)
- [`nba_api`](https://github.com/swar/nba_api) for game logs and player
  search
- [SharpAPI](https://sharpapi.io) for live player prop lines
  (`odds_client.py`) — free tier covers DraftKings + FanDuel
- Vanilla JS/HTML front end (`templates/index.html`), no build step

## Running locally

```bash
pip install -r requirements.txt
cp .env.example .env   # add a free SharpAPI key from sharpapi.io (optional —
                        # the app works fine without it, just no prop lines)
python app.py          # http://localhost:5000
```

## Deploying (Render / Railway)

The repo ships with a `Procfile` (`gunicorn app:app --bind 0.0.0.0:$PORT`),
so both platforms can build and run it with no extra config:

1. Push this repo to GitHub.
2. Create a new Web Service on [Render](https://render.com) (or Railway),
   point it at the repo.
3. Build command: `pip install -r requirements.txt`
   Start command: `gunicorn app:app --bind 0.0.0.0:$PORT` (or just let the
   Procfile handle it).
4. Deploy — no environment variables required.

## Notes

- `nba_stats.db` is gitignored; it's rebuilt automatically as players are
  searched.
- Player popularity ranking (used to sort search suggestions) loads in a
  background thread on startup so it doesn't block the server.
- Prop lines are cached per player/stat/day in SQLite so repeated lookups
  don't re-hit SharpAPI's rate limit (free tier: 12 requests/min).
- SharpAPI's free tier is DraftKings + FanDuel only, and coverage depends on
  what's actually being played — during the NBA off-season, lines will show
  up for WNBA and NBA Summer League games rather than regular-season stars.
