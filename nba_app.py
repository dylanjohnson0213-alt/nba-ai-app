from flask import Flask
import requests
import numpy as np
from datetime import datetime

app = Flask(__name__)

scoreboard_url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
summary_url = "https://site.web.api.espn.com/apis/site/v2/sports/basketball/nba/summary"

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

def minutes_to_float(min_text):
    try:
        if ":" in min_text:
            m, s = min_text.split(":")
            return int(m) + int(s) / 60
        return float(min_text)
    except:
        return 0

def projected_stat(stat, minutes):
    try:
        stat = float(stat)
        minutes = float(minutes)
        if minutes <= 0:
            return stat
        return round(stat * (48 / minutes), 1)
    except:
        return ""

@app.route("/")
def home():
    data = requests.get(scoreboard_url, timeout=10).json()
    games = data.get("events", [])

    if not games:
        return "<h1>No NBA games found right now.</h1>"

    game = games[0]
    event_id = game["id"]

    comp = game["competitions"][0]
    teams = comp["competitors"]

    home = [t for t in teams if t["homeAway"] == "home"][0]
    away = [t for t in teams if t["homeAway"] == "away"][0]

    home_team = home["team"]["abbreviation"]
    away_team = away["team"]["abbreviation"]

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

    player_rows = ""

    try:
        summary = requests.get(summary_url, params={"event": event_id}, timeout=10).json()
        players_data = summary.get("boxscore", {}).get("players", [])

        for team_block in players_data:
            team_name = team_block["team"]["abbreviation"]

            for stat_group in team_block.get("statistics", []):
                labels = stat_group.get("labels", [])

                for athlete in stat_group.get("athletes", []):
                    name = athlete["athlete"]["displayName"]
                    stats = athlete.get("stats", [])

                    stat_dict = dict(zip(labels, stats))

                    minutes = minutes_to_float(
                        stat_dict.get("MIN", stat_dict.get("Min", "0"))
                    )

                    pts = stat_dict.get("PTS", "0")
                    reb = stat_dict.get("REB", "0")
                    ast = stat_dict.get("AST", "0")

                    player_rows += f"""
                    <tr>
                        <td>{team_name}</td>
                        <td>{name}</td>
                        <td>{minutes}</td>
                        <td>{pts}</td>
                        <td>{reb}</td>
                        <td>{ast}</td>
                        <td>{projected_stat(pts, minutes)}</td>
                        <td>{projected_stat(reb, minutes)}</td>
                        <td>{projected_stat(ast, minutes)}</td>
                    </tr>
                    """

    except Exception as e:
        player_rows = f"""
        <tr>
            <td colspan="9">Player data unavailable from ESPN for this game. Error: {e}</td>
        </tr>
        """

    return f"""
    <html>
    <head>
        <meta http-equiv="refresh" content="30">
        <title>NBA Live AI Dashboard</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                background-color: #111;
                color: white;
                padding: 25px;
            }}

            h1, h2 {{
                color: #f5c542;
            }}

            table {{
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 35px;
                background-color: #1b1b1b;
            }}

            th {{
                background-color: #222;
                color: #f5c542;
                padding: 10px;
                border: 1px solid #444;
            }}

            td {{
                padding: 9px;
                text-align: center;
                border: 1px solid #333;
            }}

            tr:nth-child(even) {{
                background-color: #181818;
            }}

            .note {{
                color: #aaa;
                margin-bottom: 20px;
            }}
        </style>
    </head>

    <body>
        <h1>🏀 NBA Live AI Prediction Dashboard</h1>

        <div class="note">
            Tracking first current game from ESPN scoreboard. Auto-refreshes every 30 seconds.
            Last updated: {datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")}
        </div>

        <h2>Game Projection</h2>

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
                <th>Projected Away</th>
                <th>Projected Home</th>
                <th>Away Win %</th>
                <th>Home Win %</th>
            </tr>
            <tr>
                <td>{game["shortName"]}</td>
                <td>{status}</td>
                <td>{period}</td>
                <td>{clock}</td>
                <td>{away_team}</td>
                <td>{away_score}</td>
                <td>{home_team}</td>
                <td>{home_score}</td>
                <td>{projected_away}</td>
                <td>{projected_home}</td>
                <td>{away_win}%</td>
                <td>{home_win}%</td>
            </tr>
        </table>

        <h2>Player Stat Projections</h2>

        <table>
            <tr>
                <th>Team</th>
                <th>Player</th>
                <th>Minutes</th>
                <th>PTS</th>
                <th>REB</th>
                <th>AST</th>
                <th>Projected PTS</th>
                <th>Projected REB</th>
                <th>Projected AST</th>
            </tr>
            {player_rows}
        </table>

        <div class="note">
            Player projections use current stat × 48 / minutes played.
        </div>
    </body>
    </html>
    """

if __name__ == "__main__":
    app.run(debug=False, port=5000, use_reloader=False)
