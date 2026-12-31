"""Export next-game projections for every active rotation player to JSON.

Integrates the latest NBA injury report (if present in data/injuries/) to:
  1. Exclude players confirmed OUT from tonight's projections,
  2. Compute live MISSING_MIN per team from OUT rotation players, and
  3. Attach injury_status ("Questionable", "Probable", "Doubtful") to active players.
"""
from __future__ import annotations

import argparse
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .config import MIN_ROLL_MIN, MODEL_DIR, QUANTILES, ROOT, TARGETS
from .data import load_logs
from .features import build_features
from .schedule import fetch_schedule, next_game_by_team, upcoming_games

DEFAULT_OUT = ROOT / "ios" / "NBAStatPredictor" / "Resources" / "predictions.json"
INJURY_DIR = ROOT / "data" / "injuries"
RECENT_GAMES = 10
ACTIVE_WINDOW_DAYS = 28
ASSUMPTIONS = (
    "Each player is projected for his team's next scheduled game using opponent, venue, "
    "and confirmed teammate absences from the latest NBA injury report."
)


def _norm_name(name: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(name))
    ascii_str = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(ascii_str.lower().replace(".", "").split())


def _load_latest_injuries(lookback_files: int = 24) -> pd.DataFrame:
    if not INJURY_DIR.exists():
        return pd.DataFrame()
    csvs = sorted(INJURY_DIR.glob("*.csv"))[-lookback_files:]
    if not csvs:
        return pd.DataFrame()

    def flip_name(raw: str) -> str:
        parts = [p.strip() for p in str(raw).split(",", 1)]
        return f"{parts[1]} {parts[0]}" if len(parts) == 2 else parts[0]

    frames = []
    for path in csvs:
        df = pd.read_csv(path)
        if "Player Name" in df.columns and "Current Status" in df.columns:
            df = df.copy()
            df["_norm_name"] = df["Player Name"].apply(lambda s: _norm_name(flip_name(s)))
            df["_status"] = df["Current Status"].astype(str).str.strip()
            df["_game_date"] = pd.to_datetime(df.get("Game Date"), errors="coerce").dt.strftime("%Y-%m-%d")
            frames.append(df[["_game_date", "_norm_name", "_status"]])

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    # Keep the latest reported status per player (preserves early games that dropped off later reports)
    return combined.drop_duplicates(subset=["_norm_name"], keep="last")

    df = df.copy()
    df["_norm_name"] = df["Player Name"].apply(lambda s: _norm_name(flip_name(s)))
    df["_status"] = df["Current Status"].astype(str).str.strip()
    return df


def _pick_bundle(backend: str, bundle_path: Path | None) -> Path:
    if bundle_path:
        return bundle_path
    full = MODEL_DIR / backend / "quantile_bundle_full.joblib"
    return full if full.exists() else MODEL_DIR / backend / "quantile_bundle.joblib"


def _season_string(season_id: str) -> str:
    year = int(season_id[1:])
    return f"{year}-{(year + 1) % 100:02d}"


def _next_game_features(
    raw: pd.DataFrame,
    active: pd.DataFrame,
    next_games: dict,
    live_missing_min: dict[str, float],
):
    teams = active["TEAM_ABBREVIATION"].tolist()
    games = [next_games[t] for t in teams]
    fut = pd.DataFrame({
        "SEASON_ID": active["SEASON_ID"].values,
        "PLAYER_ID": active["PLAYER_ID"].values,
        "PLAYER_NAME": active["PLAYER_NAME"].values,
        "TEAM_ABBREVIATION": teams,
        "GAME_ID": ["FUTURE_" + g["game_id"] for g in games],
        "GAME_DATE": pd.to_datetime([g["date"] for g in games]),
        "MATCHUP": [
            f"{t} vs. {g['opp']}" if g["home"] else f"{t} @ {g['opp']}"
            for t, g in zip(teams, games)
        ],
    })
    feats = build_features(pd.concat([raw, fut], ignore_index=True), include_missing_min=True)
    is_future = feats["GAME_ID"].str.startswith("FUTURE_")
    real_feats = feats[~is_future]
    fut_feats = feats[is_future].copy()

    # Inject live missing minutes calculated from today's injury report
    fut_feats["MISSING_MIN"] = (
        fut_feats["TEAM_ABBREVIATION"].map(live_missing_min).fillna(0.0)
    )
    return real_feats, fut_feats


def build_payload(backend: str, bundle_path: Path | None, days: int) -> dict:
    path = _pick_bundle(backend, bundle_path)
    bundle = joblib.load(path)
    missing = [t for t in TARGETS if t not in bundle["models"]]
    if missing:
        raise SystemExit(
            f"{path.name} has no models for {missing}. Retrain: "
            f"python -m src.train --backend {backend} --full"
        )

    raw = load_logs()
    raw["GAME_DATE"] = pd.to_datetime(raw["GAME_DATE"])
    last_date = raw["GAME_DATE"].max()

    season = _season_string(raw.loc[raw["GAME_DATE"] == last_date, "SEASON_ID"].iloc[0])
    now = pd.Timestamp.now("UTC").tz_localize(None)
    games = upcoming_games(fetch_schedule(season), now, days)
    if not games:
        raise SystemExit(f"No upcoming {season} regular-season games in the next {days} days.")
    next_games = next_game_by_team(games)

    unknown = set(next_games) - set(raw["TEAM_ABBREVIATION"])
    if unknown:
        raise SystemExit(f"Schedule team codes not found in your game logs: {sorted(unknown)}")

    # Compute each player's recent 10-game minutes so we can calculate live MISSING_MIN
    recent_mins = (
        raw.sort_values("GAME_DATE")
        .groupby("PLAYER_ID")["MIN"]
        .apply(lambda s: s.tail(10).mean())
    )

    last_game = raw.sort_values("GAME_DATE").groupby("PLAYER_ID").tail(1).copy()
    last_game["_min_10"] = last_game["PLAYER_ID"].map(recent_mins)
    last_game["_norm_name"] = last_game["PLAYER_NAME"].apply(_norm_name)

    inj_df = _load_latest_injuries()
    status_by_name = (
        dict(zip(inj_df["_norm_name"], inj_df["_status"])) if not inj_df.empty else {}
    )
    last_game["_injury_status"] = last_game["_norm_name"].map(status_by_name)

    # Calculate live MISSING_MIN per team from rotation players marked "Out"
    out_rotation = last_game[
        (last_game["_injury_status"].str.lower() == "out")
        & (last_game["_min_10"] >= MIN_ROLL_MIN)
        & (last_game["GAME_DATE"] >= last_date - pd.DateOffset(days=30))
    ]
    live_missing_min = out_rotation.groupby("TEAM_ABBREVIATION")["_min_10"].sum().to_dict()

    # Keep active players who are not ruled Out
    active = last_game[
        (last_game["GAME_DATE"] >= last_date - pd.DateOffset(days=ACTIVE_WINDOW_DAYS))
        & last_game["TEAM_ABBREVIATION"].isin(next_games)
        & (last_game["_injury_status"].fillna("").str.lower() != "out")
    ]
    status_by_pid = dict(zip(active["PLAYER_ID"], active["_injury_status"]))

    real, fut = _next_game_features(raw, active, next_games, live_missing_min)

    opp_cols = [c for c in fut.columns if c.startswith("OPP_") and c.endswith("_ALLOWED_15")]
    recent_real = real[real["GAME_DATE"] >= last_date - pd.DateOffset(days=30)]
    for c in opp_cols:
        fut[c] = fut[c].fillna(recent_real[c].mean())
    if fut.empty:
        raise SystemExit("No rotation players found for the upcoming games.")

    cols = bundle["feature_cols"]
    for c in cols:
        if c not in fut.columns:
            fut[c] = 0.0

    X = fut[cols]
    proj = {
        t: np.sort(np.column_stack([bundle["models"][t][q].predict(X) for q in QUANTILES]), axis=1)
        for t in TARGETS
    }

    ids = set(fut["PLAYER_ID"])
    recent = (
        raw[raw["PLAYER_ID"].isin(ids)]
        .sort_values("GAME_DATE")
        .groupby("PLAYER_ID")
        .tail(RECENT_GAMES)
        .sort_values("GAME_DATE", ascending=False)
    )
    opp = recent["MATCHUP"].str.extract(r"(?:vs\.|@)\s+([A-Z]{3})")[0]
    recent = recent.assign(_opp=opp, _home=recent["MATCHUP"].str.contains(r"vs\.", na=False))
    recent_by_player = {pid: g for pid, g in recent.groupby("PLAYER_ID")}

    players = []
    for i, (_, row) in enumerate(fut.iterrows()):
        pid = int(row["PLAYER_ID"])
        projection = {
            t: {
                f"p{int(q * 100)}": round(float(max(proj[t][i, j], 0.0)), 2)
                for j, q in enumerate(QUANTILES)
            }
            for t in TARGETS
        }
        game = next_games[row["TEAM_ABBREVIATION"]]
        recent_lines = []
        for _, g in recent_by_player.get(pid, pd.DataFrame()).iterrows():
            stats = {t: float(g[t]) for t in TARGETS if pd.notna(g[t])}
            recent_lines.append({
                "date": g["GAME_DATE"].strftime("%Y-%m-%d"),
                "opp": g["_opp"],
                "home": bool(g["_home"]),
                "wl": g["WL"] if pd.notna(g["WL"]) else None,
                "min": round(float(g["MIN"]), 1) if pd.notna(g["MIN"]) else None,
                "stats": stats,
            })

        inj_status = status_by_pid.get(pid)
        players.append({
            "id": pid,
            "name": row["PLAYER_NAME"],
            "team": row["TEAM_ABBREVIATION"],
            "injury_status": inj_status if pd.notna(inj_status) else None,
            "next_game": {
                "date": game["date"],
                "opp": game["opp"],
                "home": game["home"],
                "venue": game["arena"],
            },
            "projection": projection,
            "recent": recent_lines,
        })

    players.sort(key=lambda p: p["name"])
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of": min(g["date"] for g in games),
        "trained_through": bundle.get("trained_through"),
        "data_through": last_date.strftime("%Y-%m-%d"),
        "assumptions": ASSUMPTIONS,
        "stats": TARGETS,
        "players": players,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["sklearn", "lightgbm"], default="sklearn")
    ap.add_argument("--bundle", type=Path, default=None)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    payload = build_payload(args.backend, args.bundle, args.days)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"Wrote {len(payload['players'])} players to {args.out} "
          f"({args.out.stat().st_size / 1024:.0f} KB)")
