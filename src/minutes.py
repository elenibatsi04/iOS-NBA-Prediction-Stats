"""Predict each player's minutes, using how many of his team's usual minutes are missing.

    python -m src.minutes       # compares with the last-10 average on 2025-26
"""
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .config import PROC_DIR, season_to_id

FEATURES = ["MIN_ROLL_3", "MIN_ROLL_10", "MIN_ROLL_25", "DAYS_REST", "IS_B2B", "IS_HOME",
            "MISSING_MIN"]


def missing_minutes(logs: pd.DataFrame, min_avg: float = 12.0, max_gap: int = 30) -> pd.DataFrame:
    """For every team game: the usual minutes of rotation players who did not play.

    A player counts if his latest game, at most `max_gap` days ago, was for this team.
    Only earlier games go into his average.
    """
    logs = logs.assign(GAME_DATE=pd.to_datetime(logs["GAME_DATE"]))
    roster = {}  # player id -> (team, date of last game, last 10 minutes)
    rows = []
    for date, day in logs.groupby("GAME_DATE", sort=True):
        for (game_id, team), game in day.groupby(["GAME_ID", "TEAM_ABBREVIATION"]):
            played = set(game["PLAYER_ID"])
            total = 0.0
            for pid, (p_team, last, mins) in roster.items():
                avg = sum(mins) / len(mins)
                if p_team == team and pid not in played and (date - last).days <= max_gap and avg >= min_avg:
                    total += avg
            rows.append((game_id, team, total))
        # Update only after the whole day has been read
        for r in day.itertuples():
            mins = roster.get(r.PLAYER_ID, (None, None, []))[2]
            roster[r.PLAYER_ID] = (r.TEAM_ABBREVIATION, date, (mins + [r.MIN])[-10:])
    return pd.DataFrame(rows, columns=["GAME_ID", "TEAM_ABBREVIATION", "MISSING_MIN"])


def main(val_season: str = "2025-26") -> None:
    from .data import load_logs

    feats = pd.read_parquet(PROC_DIR / "features.parquet")
    feats = feats.merge(missing_minutes(load_logs()), on=["GAME_ID", "TEAM_ABBREVIATION"], how="left")
    val_id = season_to_id(val_season)
    train, val = feats[feats["SEASON_ID"] < val_id], feats[feats["SEASON_ID"] == val_id]

    print(f"Minutes, average miss on {val_season}")
    print(f"  last-10 average:       {(val['MIN'] - val['MIN_ROLL_10']).abs().mean():.3f}")
    for name, cols in (("model, no absences", FEATURES[:-1]), ("model, with absences", FEATURES)):
        model = HistGradientBoostingRegressor(loss="absolute_error", max_iter=300,
                                              learning_rate=0.05, random_state=42)
        model.fit(train[cols], train["MIN"])
        print(f"  {name + ':':22} {(val['MIN'] - model.predict(val[cols])).abs().mean():.3f}")


if __name__ == "__main__":
    main()
