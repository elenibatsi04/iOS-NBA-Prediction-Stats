import numpy as np
import pandas as pd

from src.export import _next_game_features

STATS = ["MIN", "PTS", "REB", "AST", "FG3M", "FGA", "FG3A", "FTA", "TOV", "STL", "BLK", "PLUS_MINUS"]


def make_logs():
    """Team AAA: two players scoring i and 2i in game i. Team BBB scores ten times as much."""
    rows = []
    for i in range(1, 9):
        for team, opp, scale in (("AAA", "BBB", 1), ("BBB", "AAA", 10)):
            for k, pid in enumerate((1, 2) if team == "AAA" else (3, 4), start=1):
                row = {s: 1.0 for s in STATS}
                row.update(MIN=25.0, PTS=float(scale * i * k), SEASON_ID="22026",
                           PLAYER_ID=pid, PLAYER_NAME=f"P{pid}", TEAM_ABBREVIATION=team,
                           GAME_ID=f"00226{i:05d}", GAME_DATE=pd.Timestamp("2026-11-01") + pd.Timedelta(days=i),
                           MATCHUP=f"{team} vs. {opp}" if team == "AAA" else f"{team} @ {opp}")
                rows.append(row)
    return pd.DataFrame(rows)


NEXT = {
    "AAA": {"game_id": "0022609999", "date": "2026-12-04", "opp": "BBB", "home": True, "arena": "X"},
    "BBB": {"game_id": "0022609999", "date": "2026-12-04", "opp": "AAA", "home": False, "arena": "X"},
}


def future_rows():
    raw = make_logs()
    active = raw.sort_values("GAME_DATE").groupby("PLAYER_ID").tail(1)
    real, fut = _next_game_features(raw, active, NEXT)
    return real, fut.sort_values("PLAYER_ID").set_index("PLAYER_ID")


def test_one_row_per_player_with_the_real_venue():
    real, fut = future_rows()
    assert list(fut.index) == [1, 2, 3, 4]
    assert fut["IS_HOME"].to_dict() == {1: 1, 2: 1, 3: 0, 4: 0}
    assert (fut["OPP_ABBR"].loc[[1, 2]] == "BBB").all()
    assert not real["GAME_ID"].str.startswith("FUTURE_").any()


def test_features_use_only_past_games():
    _, fut = future_rows()
    # Player 1 scored 1..8, so the last-10 average before the new game is 4.5 (never includes the new game)
    assert fut.loc[1, "PTS_ROLL_10"] == 4.5
    assert fut.loc[2, "PTS_ROLL_10"] == 9.0


def test_opponent_baseline_is_what_the_real_opponent_allowed():
    _, fut = future_rows()
    # BBB faced AAA's two scorers: 3*i points in game i, averaging 13.5. AAA faced BBB's: 30*i, averaging 135.
    assert fut.loc[1, "OPP_PTS_ALLOWED_15"] == 13.5
    assert fut.loc[3, "OPP_PTS_ALLOWED_15"] == 135.0
