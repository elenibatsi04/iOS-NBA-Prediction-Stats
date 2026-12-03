# NBA Player Stat Quantile Predictor

An end-to-end machine learning pipeline that forecasts NBA player **Points (`PTS`)**, **Rebounds (`REB`)**, **Assists (`AST`)**, **3-Pointers Made (`FG3M`)**, **Turnovers (`TOV`)**, **Steals (`STL`)**, and **Blocks (`BLK`)** with 80% prediction intervals (`0.1` to `0.9` quantiles) and an interactive Streamlit explorer and a native iOS app. Each player is projected against his team's **real next opponent** from the NBA schedule, and the app lists the coming games by date.

<img width="603" height="1311" alt="image" src="https://github.com/user-attachments/assets/d5b6a447-cb2e-4d90-82d3-781e4f1fb984" />

<img width="603" height="1311" alt="image" src="https://github.com/user-attachments/assets/eddd717b-f9a6-4249-a805-9cd7f5c679e1" />

<img width="603" height="1311" alt="image" src="https://github.com/user-attachments/assets/ae14c293-e121-4af0-94a7-af00f6336155" />

<img width="603" height="1311" alt="image" src="https://github.com/user-attachments/assets/f97bf37f-7296-4cb7-9b70-eac58a167eef" />



## Pipeline Architecture
1. **`src/data.py`** — Downloads and caches historical NBA regular-season player game logs (`2017-18` through `2026-27`).
2. **`src/features.py`** — Computes leak-free (`shift(1)`) rolling player averages (`3`, `10`, `25` games), per-minute efficiency rates, rest/back-to-back indicators, and opponent defensive baselines.
3. **`src/train.py`** — Trains quantile regression models (`HistGradientBoostingRegressor` or `LightGBM`) using strict temporal train/validation splits.
4. **`src/evaluate.py`** — Evaluates median MAE, pinball loss, and empirical 80% interval calibration.
5. **`src/schedule.py`** — Fetches the NBA schedule and finds each team's next game, with the real opponent and venue.
6. **`src/export.py`** — Projects every active rotation player's next game against that opponent and writes `predictions.json` for the iOS app.
7. **`app/streamlit_app.py`** — Interactive web UI to inspect player projections and recent game logs.

## Quickstart
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m src.data
python -m src.features
python -m src.train --backend sklearn --val-season 2025-26
python -m src.evaluate --backend sklearn
streamlit run app/streamlit_app.py
```

## iOS app
The model runs in Python; the app (SwiftUI, iOS 17+) renders the exported projections. The main screen lists the coming games by date; tap a game for both teams' players, and a player for his full projection, 80% range and last 10 games.

```bash
python -m src.train --backend sklearn --full   # train on all games for the app
python -m src.export                           # next 7 days of games; add --days 3 for a shorter window
                                               # writes ios/NBAStatPredictor/Resources/predictions.json
cd ios && brew install xcodegen && xcodegen generate && open NBAStatPredictor.xcodeproj
```
No XcodeGen? Create a new iOS App in Xcode (SwiftUI, iOS 17), delete its generated Swift files, and drag in
the contents of `ios/NBAStatPredictor/` (check "Copy items if needed" and your app target).

To update projections without a new App Store build, host `predictions.json` anywhere with a public URL and paste it
into the app's Settings (gear icon). `scripts/daily_update.sh` does the whole daily refresh (new games, features, weekly retraining, export, push). I schedule it
with `launchd` on macOS.

Note: For daily updates add https://raw.githubusercontent.com/elenibatsi04/iOS-NBA-Prediction-Stats/main/ios/NBAStatPredictor/Resources/predictions.json to the settings

## Tests
```bash
python -m pytest
```
Covers the schedule parsing and checks that the opponent baseline comes from the real opponent and that features use only past games.

## Data
Game logs and the schedule come from NBA's public stats endpoints. This is a personal learning project and isn't affiliated with or endorsed by the NBA.
