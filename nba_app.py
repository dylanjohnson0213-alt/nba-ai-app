from flask import Flask
import requests
import numpy as np
from datetime import datetime
import os

app = Flask(__name__)

ODDS_API_KEY = os.getenv("ODDS_API_KEY")

scoreboard_url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
odds_url = "https://api.the-odds-api.com/v4/sports/basketball_nba/odds"

def clock_to_seconds(clock):
    try:
        m, s = clock.split(":")
        return int(m) * 60 + int(s)
    except:
        return 0

def estimate_seconds_left(period, clock):
    if period <= 4:
        elapsed = (period - 1) * 720 + (720 - clock_to_seconds(clock))
        return max(2880 - elapsed, 0)
    return clock_to_seconds(clock)

def win_probability(score_margin, seconds_left):
    time_factor = 1 - (seconds_left / 2880)
    time_factor = max(0, min(time_factor, 1))
    strength = score_margin * (1 + 3 * time_factor)
    return round((1 / (1 + np.exp(-strength / 8))) * 100, 2)

def projected_score(score, seconds_left):
    seconds_played = 2880 - seconds_left
    if seconds_played <= 0:
        return score
    return round(score * (2880 / seconds_played))

def american_to_implied_prob(odds):
    try:
        odds = float(odds)
        if odds > 0:
            return round(100 / (odds + 100) * 100, 2)
        return round(abs(odds) / (abs(odds) + 100) * 100, 2)
    except:
        return ""

def get_live_odds():
    if not ODDS_API_KEY:
        return {}

    try:
        params = {
            "apiKey": ODDS_API_KEY,
            "regions": "us",
            "markets": "h2h,spreads,totals",
            "oddsFormat": "american"
        }

        data = requests.get(odds_url, params=params, timeout=10).json()
        odds_lookup = {}

        for game in data:
            home_team = game.get("home_team")
            away_team = game.get("away_team")

            odds_data = {
                "home_moneyline": "",
                "away_moneyline": "",
                "home_implied": "",
                "away_implied": "",
                "home_spread": "",
                "away_spread": "",
                "total": ""
            }

            if not game.get("bookmakers"):
                continue

            book = game["bookmakers"][0]

            for market in book.get("markets", []):
                if market["key"] == "h2h":
                    for outcome in market["outcomes"]:
                        if outcome["name"] == home_team:
                            odds_data["home_moneyline"] = outcome["price"]
                            odds_data["home_implied"] = american_to_implied_prob(outcome["price"])
                        elif outcome["name"] == away_team:
                            odds_data["away_moneyline"] = outcome["price"]
                            odds_data["away_implied"] = american_to_implied_prob(outcome["price"])

                if market["key"] == "spreads":
                    for outcome in market["outcomes"]:
                        if outcome["name"] == home_team:
                            odds_data["home_spread"] = outcome.get("point", "")
                        elif outcome["name"] == away_team:
                            odds_data["away_spread"] = outcome.get("point", "")

                if market["key"] == "totals":
                    for outcome in market["outcomes"]:
                        odds_data["total"] = outcome.get("point", "")

            odds_lookup[(home_team, away_team)] = odds_data

        return odds_lookup

    except Exception as e:
        print("Odds error:", e)
        return {}

@app.route("/")
def home():
    try:
        data = requests.get(scoreboard_url, timeout=10).json()
        odds_lookup = get_live_odds()
    except Exception as e:
        return f"<h1>Error loading data</h1><p>{e}</p>"

    rows = ""

    for game in data.get("events", []):
        comp = game["competitions"][0]
        teams = comp["competitors"]

        home = [t for t in teams if t["homeAway"] == "home"][0]
        away = [t for t in teams if t["homeAway"] == "away"][0]

        home_abbr = home["team"]["abbreviation"]
        away_abbr = away["team"]["abbreviation"]

        home_name = home["team"]["displayName"]
        away_name = away["team"]["displayName"]

        home_score = int(home.get("score", 0))
        away_score = int(away.get("score", 0))

        period = comp["status"].get("period", 0)
        clock = comp["status"].get("displayClock", "")
        status = comp["status"]["type"]["description"]

        seconds_left = estimate_seconds_left(period, clock)

        home_win = win_probability(home_score - away_score, seconds_left)
        away_win = round(100 - home_win, 2)

        projected_home = projected_score(home_score, seconds_left)
        projected_away = projected_score(away_score, seconds_left)

        odds = odds_lookup.get((home_name, away_name), {})

        home_implied = odds.get("home_implied", "")
        away_implied = odds.get("away_implied", "")

        edge = ""
        try:
            edge = round(home_win - float(home_implied), 2)
        except:
            edge = ""

        rows += f"""
        <tr>
            <td>{game["shortName"]}</td>
            <td>{status}</td>
            <td>{period}</td>
            <td>{clock}</td>
            <td>{away_abbr}</td>
            <td>{away_score}</td>
            <td>{home_abbr}</td>
            <td>{home_score}</td>
            <td>{projected_away}</td>
            <td>{projected_home}</td>
            <td>{away_win}%</td>
            <td>{home_win}%</td>
            <td>{odds.get("away_moneyline", "")}</td>
            <td>{odds.get("home_moneyline", "")}</td>
            <td>{away_implied}%</td>
            <td>{home_implied}%</td>
            <td>{odds.get("away_spread", "")}</td>
            <td>{odds.get("home_spread", "")}</td>
            <td>{odds.get("total", "")}</td>
            <td>{edge}</td>
        </tr>
        """

    return f"""
    <html>
    <head>
        <meta http-equiv="refresh" content="30">
        <title>NBA AI Dashboard</title>

        <style>
            body {{
                font-family: Arial, sans-serif;
                background-color: #111;
                color: white;
                padding: 25px;
            }}

            h1 {{
                color: #f5c542;
            }}

            table {{
                width: 100%;
                border-collapse: collapse;
                background-color: #1b1b1b;
                font-size: 13px;
            }}

            th {{
                background-color: #222;
                color: #f5c542;
                padding: 8px;
                border: 1px solid #444;
            }}

            td {{
                padding: 7px;
                text-align: center;
                border: 1px solid #333;
            }}

            tr:nth-child(even) {{
                background-color: #181818;
            }}

            .note {{
                margin-top: 20px;
                color: #aaa;
                font-size: 14px;
            }}
        </style>
    </head>

    <body>
        <h1>🏀 NBA Live AI + Betting Odds Dashboard</h1>

        <div class="note">
            Auto-refreshes every 30 seconds. Last updated: {datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")}
        </div>

        <table>
            <tr>
                <th>Game</th>
                <th>Status</th>
                <th>Period</th>
                <th>Clock</th>
                <th>Away</th>
                <th>Away Score</th>
                <th>Home</th>
                <th>Home Score</th>
                <th>Proj Away</th>
                <th>Proj Home</th>
                <th>Away Win %</th>
                <th>Home Win %</th>
                <th>Away ML</th>
                <th>Home ML</th>
                <th>Away Implied %</th>
                <th>Home Implied %</th>
                <th>Away Spread</th>
                <th>Home Spread</th>
                <th>Total</th>
                <th>Home Edge</th>
            </tr>
            {rows}
        </table>

        <div class="note">
            Home Edge = your model's home win probability minus sportsbook implied home probability.
        </div>
    </body>
    </html>
    """

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
