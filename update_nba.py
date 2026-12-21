import json
import urllib.request
from datetime import datetime

# Squadre da aggiornare (puoi aggiungerne altre usando i codici ESPN: lal, bos, den, gsw, mil, phx, mia, nyk, phi, dal...)
TEAMS = {
    "LAL": {"espn_id": 13, "name": "Los Angeles Lakers"},
    "BOS": {"espn_id": 2, "name": "Boston Celtics"},
    "DEN": {"espn_id": 7, "name": "Denver Nuggets"},
    "GSW": {"espn_id": 9, "name": "Golden State Warriors"},
    "MIL": {"espn_id": 15, "name": "Milwaukee Bucks"},
}

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_team_last5(espn_id):
    # Prende il roster della squadra
    roster_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{espn_id}/roster"
    roster_data = fetch_json(roster_url)
    players_out = []

    athletes = roster_data.get("athletes", [])
    for athlete in athletes[:6]:  # Prende i primi 6 giocatori del roster per velocità
        pid = athlete.get("id")
        name = athlete.get("displayName", "Unknown")
        pos = athlete.get("position", {}).get("abbreviation", "-")
        try:
            gamelog_url = f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{pid}/gamelog"
            log = fetch_json(gamelog_url)
            labels = log.get("labels", [])
            events_map = log.get("events", {})
            season_types = log.get("seasonTypes", [])
            if not season_types:
                continue

            # Prende le ultime 5 partite della stagione corrente
            raw_events = season_types[0].get("categories", [{}])[0].get("events", [])[:5]
            games = []
            for ev in raw_events:
                ev_id = ev.get("eventId")
                stats = ev.get("stats", [])
                stat_dict = dict(zip(labels, stats))
                ev_info = events_map.get(str(ev_id), {})
                opp = ev_info.get("opponent", {}).get("abbreviation", "NBA")
                at_vs = ev_info.get("atVs", "vs")
                games.append({
                    "opp": f"{at_vs} {opp}",
                    "pts": int(float(stat_dict.get("PTS", 0))),
                    "fg3m": int(str(stat_dict.get("3PT", "0-0")).split("-")[0]),
                    "reb": int(float(stat_dict.get("REB", 0))),
                    "ast": int(float(stat_dict.get("AST", 0))),
                })
            if games:
                players_out.append({
                    "name": name,
                    "pos": pos,
                    "games": games
                })
        except Exception:
            continue
    return players_out

def main():
    result = {
        "updated": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "teams": {}
    }
    for code, info in TEAMS.items():
        players = get_team_last5(info["espn_id"])
        if players:
            result["teams"][code] = {
                "name": info["name"],
                "players": players
            }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
