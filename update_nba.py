import json
import datetime
import urllib.request
import urllib.error

HEADERS = {"User-Agent": "Mozilla/5.0"}

def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

# 1. Recupera le partite di oggi (orario USA/ET) dal calendario ESPN
def get_today_matchups():
    matchups = {}
    try:
        # Controlla oggi e domani (per coprire la notte italiana)
        now = datetime.datetime.utcnow()
        dates = [now.strftime("%Y%m%d"), (now + datetime.timedelta(days=1)).strftime("%Y%m%d")]
        for d in dates:
            url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d}"
            data = fetch_json(url)
            for ev in data.get("events", []):
                comp = ev.get("competitions", [{}])[0]
                competitors = comp.get("competitors", [])
                if len(competitors) < 2:
                    continue
                t_iso = ev.get("date", "")
                time_label = ""
                if t_iso:
                    try:
                        dt = datetime.datetime.fromisoformat(t_iso.replace("Z", "+00:00"))
                        # Converte approssimativamente in ora italiana (CET +1)
                        dt_it = dt + datetime.timedelta(hours=1)
                        time_label = dt_it.strftime("%H:%M")
                    except Exception:
                        pass
                home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
                away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
                h_abbr = home["team"]["abbreviation"]
                a_abbr = away["team"]["abbreviation"]
                if h_abbr not in matchups:
                    matchups[h_abbr] = f"vs {a_abbr}" + (f" • {time_label}" if time_label else "")
                if a_abbr not in matchups:
                    matchups[a_abbr] = f"@ {h_abbr}" + (f" • {time_label}" if time_label else "")
    except Exception as e:
        print("Avviso scoreboard:", e)
    return matchups

# 2. Recupera tutte le squadre NBA
def main():
    matchups = get_today_matchups()
    teams_url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"
    teams_data = fetch_json(teams_url)
    teams_list = teams_data["sports"][0]["leagues"][0]["teams"]

    output = {
        "updated": datetime.datetime.now().strftime("%d/%m %H:%M"),
        "teams": {}
    }

    for item in teams_list:
        t = item["team"]
        t_id = t["id"]
        abbr = t["abbreviation"]
        name = t["displayName"]
        print(f"Elaborazione {abbr}...")

        # Roster + Infortuni
        roster_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{t_id}/roster"
        try:
            r_data = fetch_json(roster_url)
        except Exception:
            continue

        athletes = r_data.get("athletes", [])
        players_out = []

        for a in athletes:
            p_id = a.get("id")
            p_name = a.get("displayName", "")
            pos = a.get("position", {}).get("abbreviation", "G")
            injuries = a.get("injuries", [])
            injury_status = injuries[0].get("status", "") if injuries else ""

            # Ultime 10 partite (gamelog)
            games = []
            try:
                gl_url = f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{p_id}/gamelog"
                gl_data = fetch_json(gl_url)
                names = gl_data.get("names", [])
                events_meta = gl_data.get("events", {})

                def idx(col):
                    return names.index(col) if col in names else -1

                i_min = idx("minutes")
                i_pts = idx("points")
                i_reb = idx("totalRebounds")
                i_ast = idx("assists")
                i_3pt = idx("threePointFieldGoalsMade-threePointFieldGoalsAttempted")

                for st in gl_data.get("seasonTypes", []):
                    for cat in st.get("categories", []):
                        for ev in cat.get("events", []):
                            ev_id = ev.get("eventId")
                            stats = ev.get("stats", [])
                            if not stats:
                                continue
                            meta = events_meta.get(ev_id, {})
                            at_vs = meta.get("atVs", "")
                            opp_abbr = meta.get("opponent", {}).get("abbreviation", "")
                            opp_str = f"{at_vs} {opp_abbr}".strip()
                            is_home = (at_vs == "vs")

                            min_val = 0
                            if i_min >= 0 and i_min < len(stats):
                                m_raw = str(stats[i_min]).split(":")[0]
                                min_val = int(m_raw) if m_raw.isdigit() else 0

                            pts_val = int(stats[i_pts]) if i_pts >= 0 and i_pts < len(stats) and str(stats[i_pts]).isdigit() else 0
                            reb_val = int(stats[i_reb]) if i_reb >= 0 and i_reb < len(stats) and str(stats[i_reb]).isdigit() else 0
                            ast_val = int(stats[i_ast]) if i_ast >= 0 and i_ast < len(stats) and str(stats[i_ast]).isdigit() else 0

                            fg3m = 0
                            if i_3pt >= 0 and i_3pt < len(stats):
                                fg3m_raw = str(stats[i_3pt]).split("-")[0]
                                fg3m = int(fg3m_raw) if fg3m_raw.isdigit() else 0

                            games.append({
                                "opp": opp_str,
                                "home": is_home,
                                "min": min_val,
                                "pts": pts_val,
                                "reb": reb_val,
                                "ast": ast_val,
                                "fg3m": fg3m
                            })
                            if len(games) >= 10:
                                break
                        if len(games) >= 10:
                            break
                    if len(games) >= 10:
                        break
            except Exception:
                pass

            if games:
                players_out.append({
                    "name": p_name,
                    "pos": pos,
                    "injury": injury_status,
                    "games": games[:10]
                })

        output["teams"][abbr] = {
            "name": name,
            "next_game": matchups.get(abbr, ""),
            "players": players_out
        }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Fatto! data.json aggiornato con L10 e Matchup.")

if __name__ == "__main__":
    main()
