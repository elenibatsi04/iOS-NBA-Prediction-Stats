"""Download the newest official NBA injury report (needs Java and `pip install nbainjuries`).

    python -m src.injuries      # saves data/injuries/<report time, ET>.csv
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import ROOT

OUT_DIR = ROOT / "data" / "injuries"


def report_times(now_et: datetime, hours: int = 24):
    """15-minute report slots, newest first."""
    t = now_et.replace(minute=now_et.minute // 15 * 15, second=0, microsecond=0)
    for _ in range(hours * 4):
        yield t
        t -= timedelta(minutes=15)


def main() -> None:
    from nbainjuries import injury

    now_et = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    for t in report_times(now_et):
        if injury.check_reportvalid(t):
            df = injury.get_reportdata(t, return_df=True)
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            path = OUT_DIR / f"{t:%Y-%m-%d_%H%M}.csv"
            df.to_csv(path, index=False)
            print(f"Saved {len(df)} rows to {path}")
            print(df["Current Status"].value_counts().to_string())
            return
    raise SystemExit("No injury report found in the last 24 hours.")


if __name__ == "__main__":
    main()
