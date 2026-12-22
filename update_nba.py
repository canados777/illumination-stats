import json
import urllib.request
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_all_teams():
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams?limit=50"
    data = fetch_json(url)
    teams = {}
    for item in data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", []):
        t = item.get("team", {})
        code = t.get("abbreviation")
        espn_id = t.get("id")
        name = t.get("displayName", code)
        if code and espn_id:
            teams[code] = {"espn_id": espn_id, "name": name}
    return teams

def get_all_injuries():
    """Scarica la lista infortunati NBA aggiornata da ESPN (gratis)."""
    injuries_map = {}
    try:
        url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
        data = fetch_json(url)
        for team_entry in data.get("injuries", []):
            for inj in team_entry.get("injuries", []):
                athlete = inj.get("athlete", {})
                aid = str(athlete.get("id", ""))
                name = athlete.get("displayName", "").lower().strip()
                status = inj.get("status", "")
                if not status:
                    status = inj.get("shortComment", "")
                if status:
                    if aid:
                        injuries_map[aid] = status
                    if name:
                        injuries_map[name] = status
    except Exception:
        pass
    return injuries_map

def get_player_last5(athlete, injuries_map):
    pid = str(athlete.get("id", ""))
    name = athlete.get("displayName", "Unknown")
    pos = athlete.get("position", {}).get("abbreviation", "-")

    # Cerca stato infortunio sia nella mappa ESPN che direttamente nel roster
    injury = injuries_map.get(pid) or injuries_map.get(name.lower().strip()) or ""
    if not injury:
        roster_inj = athlete.get("injuries", [])
        if roster_inj and isinstance(roster_inj, list):
            injury = roster_inj[0].get("status", "")

    try:
        gamelog_url = f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{pid}/gamelog"
        log = fetch_json(gamelog_url)
        labels = log.get("labels", [])
        events_map = log.get("events", {})
        season_types = log.get("seasonTypes", [])
        if not season_types:
            return None

        raw_events = season_types[0].get("categories", [{}])[0].get("events", [])[:5]
        games = []
        for ev in raw_events:
            ev_id = ev.get("eventId")
            stats = ev.get("stats", [])
            stat_dict = dict(zip(labels, stats))
            ev_info = events_map.get(str(ev_id), {})
            opp = ev_info.get("opponent", {}).get("abbreviation", "NBA")
            at_vs = ev_info.get("atVs", "vs")
            is_home = (at_vs == "vs")

            # Minuti giocati (gestisce sia "32" che "32:15")
            raw_min = str(stat_dict.get("MIN", "0"))
            try:
                mins = int(float(raw_min.split(":")[0]))
            except Exception:
                mins = 0

            games.append({
                "opp": f"{at_vs} {opp}",
                "home": is_home,
                "min": mins,
                "pts": int(float(stat_dict.get("PTS", 0))),
                "fg3m": int(str(stat_dict.get("3PT", "0-0")).split("-")[0]),
                "reb": int(float(stat_dict.get("REB", 0))),
                "ast": int(float(stat_dict.get("AST", 0))),
            })
        if games:
            player_obj = {
                "name": name,
                "pos": pos,
                "games": games
            }
            if injury:
                player_obj["injury"] = injury
            return player_obj
    except Exception:
        return None
    return None

def get_team_last5(espn_id, injuries_map):
    roster_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{espn_id}/roster"
    roster_data = fetch_json(roster_url)
    athletes = roster_data.get("athletes", [])
    players_out = []

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(get_player_last5, athlete, injuries_map) for athlete in athletes]
        for f in as_completed(futures):
            p = f.result()
            if p:
                players_out.append(p)

    players_out.sort(key=lambda x: x["name"])
    return players_out

def main():
    all_teams = get_all_teams()
    injuries_map = get_all_injuries()
    result = {
        "updated": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "teams": {}
    }

    for code in sorted(all_teams.keys()):
        info = all_teams[code]
        try:
            players = get_team_last5(info["espn_id"], injuries_map)
            if players:
                result["teams"][code] = {
                    "name": info["name"],
                    "players": players
                }
        except Exception:
            continue

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
