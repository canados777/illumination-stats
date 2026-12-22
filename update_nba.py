import datetime
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"
ROSTER_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{team_id}/roster"
GAMELOG_URL = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{athlete_id}/gamelog"


def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_today_matchups():
    """Restituisce solo le partite in programma stanotte con orario italiano."""
    matchups = {}
    now = datetime.datetime.utcnow()
    # Solo la data di oggi (turno NBA di stanotte in ora italiana)
    date_str = now.strftime("%Y%m%d")

    try:
        data = fetch_json(f"{SCOREBOARD_URL}?dates={date_str}")
        for event in data.get("events", []):
            ev_date_str = event.get("date", "")
            time_it = ""
            if ev_date_str:
                dt_utc = datetime.datetime.strptime(ev_date_str[:16], "%Y-%m-%dT%H:%M")
                dt_it = dt_utc + datetime.timedelta(hours=1)
                time_it = dt_it.strftime("%H:%M")

            comps = event.get("competitions", [])
            if not comps:
                continue
            competitors = comps[0].get("competitors", [])
            if len(competitors) != 2:
                continue

            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue

            h_abbr = home["team"]["abbreviation"]
            a_abbr = away["team"]["abbreviation"]

            suffix = f" • {time_it}" if time_it else ""
            matchups[h_abbr] = f"vs {a_abbr}{suffix}"
            matchups[a_abbr] = f"@ {h_abbr}{suffix}"
    except Exception as e:
        print(f"Errore scoreboard: {e}")

    return matchups


def get_player_gamelog(athlete_id):
    """Scarica le ultime 10 partite del giocatore."""
    try:
        data = fetch_json(GAMELOG_URL.format(athlete_id=athlete_id))
        events = data.get("events", {})
        labels = data.get("labels", [])

        idx_min = labels.index("MIN") if "MIN" in labels else -1
        idx_pts = labels.index("PTS") if "PTS" in labels else -1
        idx_reb = labels.index("REB") if "REB" in labels else -1
        idx_ast = labels.index("AST") if "AST" in labels else -1
        idx_3pt = labels.index("3PT") if "3PT" in labels else -1

        games = []
        for st in data.get("seasonTypes", []):
            for cat in st.get("categories", []):
                if cat.get("type") != "event":
                    continue
                for ev in cat.get("events", []):
                    ev_id = ev.get("eventId")
                    stats = ev.get("stats", [])
                    if not stats or ev_id not in events:
                        continue

                    ev_info = events[ev_id]
                    at_vs = ev_info.get("atVs", "vs")
                    opp_abbr = ev_info.get("opponent", {}).get("abbreviation", "")
                    is_home = at_vs == "vs"

                    def safe_int(idx):
                        if idx < 0 or idx >= len(stats):
                            return 0
                        val = str(stats[idx]).split("-")[0]
                        try:
                            return int(float(val))
                        except ValueError:
                            return 0

                    games.append({
                        "opp": f"{at_vs} {opp_abbr}",
                        "home": is_home,
                        "min": safe_int(idx_min),
                        "pts": safe_int(idx_pts),
                        "reb": safe_int(idx_reb),
                        "ast": safe_int(idx_ast),
                        "fg3m": safe_int(idx_3pt),
                    })
                    if len(games) >= 10:
                        return games
        return games
    except Exception:
        return []


def process_player(athlete):
    athlete_id = athlete.get("id")
    name = athlete.get("displayName", "")
    pos = athlete.get("position", {}).get("abbreviation", "F")
    if pos in ("PG", "SG"):
        pos = "G"
    elif pos in ("SF", "PF"):
        pos = "F"

    injuries = athlete.get("injuries", [])
    injury_status = injuries[0].get("status", "") if injuries else ""

    games = get_player_gamelog(athlete_id)
    if not games:
        return None

    return {
        "name": name,
        "pos": pos,
        "injury": injury_status,
        "games": games,
    }


def main():
    matchups = get_today_matchups()
    teams_data = fetch_json(TEAMS_URL)
    raw_teams = teams_data["sports"][0]["leagues"][0]["teams"]

    output = {
        "updated": (datetime.datetime.utcnow() + datetime.timedelta(hours=1)).strftime("%d/%m %H:%M"),
        "teams": {},
    }

    for entry in raw_teams:
        t = entry["team"]
        t_id = t["id"]
        abbr = t["abbreviation"]
        name = t["displayName"]
        print(f"Aggiorno {abbr} ({name})...")

        try:
            roster = fetch_json(ROSTER_URL.format(team_id=t_id))
            athletes = []
            for group in roster.get("athletes", []):
                if "items" in group:
                    athletes.extend(group["items"])
                else:
                    athletes.append(group)

            with ThreadPoolExecutor(max_workers=6) as ex:
                players = [p for p in ex.map(process_player, athletes) if p is not None]

            players.sort(key=lambda x: x["name"])
            output["teams"][abbr] = {
                "name": name,
                "next_game": matchups.get(abbr, ""),
                "players": players,
            }
        except Exception as e:
            print(f"Errore su {abbr}: {e}")

        time.sleep(0.2)

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("data.json aggiornato con successo!")


if __name__ == "__main__":
    main()
