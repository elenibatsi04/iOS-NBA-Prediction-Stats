import argparse
import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from .config import MODEL_DIR, PROC_DIR, QUANTILES, TARGETS, season_to_id

NON_FEATURE_COLS = {
    "SEASON_ID", "PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION",
    "TEAM_NAME", "GAME_ID", "GAME_DATE", "MATCHUP", "WL", "OPP_ABBR",
    "MIN", "FGM", "FGA", "FG_PCT", "FG3M", "FG3A", "FG3_PCT", "FTM", "FTA",
    "FT_PCT", "OREB", "DREB", "REB", "AST", "STL", "BLK", "TOV", "PF", "PTS",
    "PLUS_MINUS", "FANTASY_PTS", "VIDEO_AVAILABLE",
}


def get_feature_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in NON_FEATURE_COLS]


def make_estimator(backend: str, quantile: float):
    # Stronger regularization on extreme outer tails (p10, p90) to prevent overfitting noise
    is_extreme = quantile <= 0.15 or quantile >= 0.85
    leaves = 15 if is_extreme else 31
    min_leaf = 50 if is_extreme else 20

    if backend == "lightgbm":
        import lightgbm as lgb
        return lgb.LGBMRegressor(
            objective="quantile",
            alpha=quantile,
            n_estimators=400,
            learning_rate=0.04,
            num_leaves=leaves,
            min_child_samples=min_leaf,
            subsample_for_bin=50000,
            random_state=42,
            verbose=-1,
        )
    return HistGradientBoostingRegressor(
        loss="quantile",
        quantile=quantile,
        max_iter=300,
        learning_rate=0.05,
        max_leaf_nodes=leaves,
        min_samples_leaf=min_leaf,
        random_state=42,
    )


def train(val_season: str = "2025-26", backend: str = "sklearn", full: bool = False) -> None:
    df = pd.read_parquet(PROC_DIR / "features.parquet")
    val_id = season_to_id(val_season)

    train_df = df if full else df[df["SEASON_ID"] < val_id]
    feature_cols = get_feature_cols(df)

    out_dir = MODEL_DIR / backend
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = {
        "feature_cols": feature_cols,
        "val_season": None if full else val_season,
        "trained_through": str(pd.to_datetime(train_df["GAME_DATE"]).max().date()),
        "models": {},
    }

    for target in TARGETS:
        bundle["models"][target] = {}
        for q in QUANTILES:
            model = make_estimator(backend, q)
            model.fit(train_df[feature_cols], train_df[target])
            bundle["models"][target][q] = model
        print(f"[trained] {target} across quantiles {QUANTILES}")

    name = "quantile_bundle_full.joblib" if full else "quantile_bundle.joblib"
    joblib.dump(bundle, out_dir / name)
    print(f"Saved model bundle to {out_dir / name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--val-season", default="2025-26")
    ap.add_argument("--backend", choices=["sklearn", "lightgbm"], default="sklearn")
    ap.add_argument("--full", action="store_true", help="train on all data (for the app)")
    args = ap.parse_args()
    train(val_season=args.val_season, backend=args.backend, full=args.full)
