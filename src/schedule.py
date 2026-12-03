"""Upcoming NBA games, from the stats.nba.com schedule.

A game code looks like "20261204/PHIATL": date, then the AWAY team, then the HOME team.
"""
import pandas as pd

from .data import HEADERS

URL = "https://stats.nba.com/stats/scheduleleaguev2"


def fetch_schedule(season: str) -> list:
    from curl_cffi import requests as cffi_requests  # same approach as src/data.py

    resp = cffi_requests.get(
        URL, params={"LeagueID": "00", "Season": season},
        headers=HEADERS, impersonate="chrome124", timeout=60,
    )
    resp.raise_for_status()
    games = []
    for day in resp.json()["leagueSchedule"]["gameDates"]:
        games.extend(day["games"])
    return games


def upcoming_games(schedule: list, now: pd.Timestamp, days: int) -> list:
    """Regular-season games not yet started, tipping off within the next `days` days."""
    games = []
    for g in schedule:
        if not g["gameId"].startswith("002") or g["gameStatus"] != 1:
            continue  # 002 = regular season; status 1 = scheduled
        tip = pd.Timestamp(g["gameDateTimeUTC"]).tz_convert("UTC").tz_localize(None)
        if tip <= now or tip > now + pd.Timedelta(days=days):
            continue
        parts = str(g.get("gameCode") or "").split("/")
        if len(parts) != 2 or len(parts[1]) != 6:
            continue  # teams not decided yet (no "AWAYHOME" part in the game code)
        matchup = parts[1]
        games.append({
            "game_id": g["gameId"],
            "date": g["gameDateEst"][:10],  # the game's date in US Eastern time
            "tip_utc": tip,
            "away": matchup[:3],
            "home": matchup[3:],
            "arena": g.get("arenaName"),
        })
    return games


def next_game_by_team(games: list) -> dict:
    """Each team's earliest upcoming game, as seen from that team."""
    result = {}
    for g in sorted(games, key=lambda g: (g["tip_utc"], g["game_id"])):
        for team, opp, is_home in ((g["home"], g["away"], True), (g["away"], g["home"], False)):
            result.setdefault(team, {
                "game_id": g["game_id"], "date": g["date"], "opp": opp,
                "home": is_home, "arena": g["arena"],
            })
    return result
