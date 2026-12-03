import pandas as pd

from src.schedule import next_game_by_team, upcoming_games

NOW = pd.Timestamp("2026-12-03 12:00")


def game(game_id, code, status, tip, date, arena="ARENA"):
    return {"gameId": game_id, "gameCode": code, "gameStatus": status,
            "gameDateTimeUTC": tip, "gameDateEst": date + "T00:00:00Z", "arenaName": arena}


SCHEDULE = [
    game("0012600009", "20261203/MIATOR", 1, "2026-12-04T00:00:00Z", "2026-12-03"),   # preseason
    game("0022601100", "20261201/BOSNYK", 3, "2026-12-02T00:00:00Z", "2026-12-01"),   # already final
    game("0022601202", "20261204/PHIATL", 1, "2026-12-05T00:00:00Z", "2026-12-04", "State Farm Arena"),
    game("0022601210", "20261205/ATLBOS", 1, "2026-12-06T00:00:00Z", "2026-12-05"),
    game("0022601250", "20261206/", 1, "2026-12-07T00:00:00Z", "2026-12-06"),         # teams still to be decided
    game("0022601251", "", 1, "2026-12-07T00:00:00Z", "2026-12-06"),                 # no game code at all
    game("0022601300", "20261230/PHIBOS", 1, "2026-12-31T00:00:00Z", "2026-12-30"),   # too far ahead
]


def test_only_unplayed_regular_season_games_in_window():
    games = upcoming_games(SCHEDULE, NOW, days=7)
    assert [g["game_id"] for g in games] == ["0022601202", "0022601210"]


def test_game_code_is_away_then_home():
    first = upcoming_games(SCHEDULE, NOW, days=7)[0]
    assert (first["away"], first["home"]) == ("PHI", "ATL")
    assert first["arena"] == "State Farm Arena" and first["date"] == "2026-12-04"


def test_each_team_gets_its_earliest_game_from_its_own_side():
    nxt = next_game_by_team(upcoming_games(SCHEDULE, NOW, days=7))
    assert nxt["ATL"]["opp"] == "PHI" and nxt["ATL"]["home"] is True   # not the later game at BOS
    assert nxt["PHI"]["opp"] == "ATL" and nxt["PHI"]["home"] is False
    assert nxt["BOS"]["opp"] == "ATL" and nxt["BOS"]["home"] is True
