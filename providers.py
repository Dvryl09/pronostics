"""football-data.org : calendrier, résultats, buteurs (jeton gratuit).
football-data.co.uk : corners, cartons, tirs cadrés (fichiers CSV sans clé)."""
import csv, io, json, os, time, urllib.error, urllib.request
from collections import Counter
from datetime import date, datetime, timedelta

# code football-data.org, code football-data.co.uk
LEAGUES = [
    {"name": "Premier League", "org": "PL",  "csv": "E0"},
    {"name": "Liga",           "org": "PD",  "csv": "SP1"},
    {"name": "Serie A",        "org": "SA",  "csv": "I1"},
    {"name": "Bundesliga",     "org": "BL1", "csv": "D1"},
    {"name": "Ligue 1",        "org": "FL1", "csv": "F1"},
]
STAT_KEYS = ("hc", "ac", "hst", "ast", "hcards", "acards")

def http(url, headers=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pronos/1.0", **(headers or {})})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            time.sleep(61)
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
            time.sleep(5)

def api(path, token):
    time.sleep(6.5)  # plan gratuit : 10 requêtes par minute
    return json.loads(http(f"https://api.football-data.org/v4/{path}", {"X-Auth-Token": token}))

def num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None

def csv_stats(code, now):
    start = now.year if now.month >= 7 else now.year - 1
    url = f"https://www.football-data.co.uk/mmz4281/{start % 100:02d}{(start + 1) % 100:02d}/{code}.csv"
    text = http(url).decode("utf-8-sig", errors="replace")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        if not r.get("HomeTeam") or num(r.get("FTHG")) is None:
            continue
        d = r["Date"]
        fmt = "%d/%m/%Y" if len(d.split("/")[-1]) == 4 else "%d/%m/%y"
        def cards(y, red):
            a, b = num(r.get(y)), num(r.get(red))
            return None if a is None else a + (b or 0)
        rows.append({"day": datetime.strptime(d, fmt).date(), "home": r["HomeTeam"], "away": r["AwayTeam"],
                     "score": (num(r["FTHG"]), num(r["FTAG"])),
                     "hc": num(r.get("HC")), "ac": num(r.get("AC")),
                     "hst": num(r.get("HST")), "ast": num(r.get("AST")),
                     "hcards": cards("HY", "HR"), "acards": cards("AY", "AR")})
    return rows

def add_stats(matches, rows):
    """Associe les deux sources sans liste de noms : deux équipes sont identiques
    si elles jouent le même jour, du même côté, avec le même score, de façon répétée."""
    votes = {}
    for m in matches:
        day = date.fromisoformat(m["date"][:10])
        for r in rows:
            if abs((r["day"] - day).days) <= 1 and r["score"] == (m["hg"], m["ag"]):
                votes.setdefault(m["home_id"], Counter())[r["home"]] += 1
                votes.setdefault(m["away_id"], Counter())[r["away"]] += 1
    names = {team: c.most_common(1)[0][0] for team, c in votes.items()}
    for m in matches:
        day = date.fromisoformat(m["date"][:10])
        for r in rows:
            if (abs((r["day"] - day).days) <= 1 and r["home"] == names.get(m["home_id"])
                    and r["away"] == names.get(m["away_id"])):
                m.update({k: r[k] for k in STAT_KEYS})
                break

def load(now, days):
    token = (os.environ.get("FOOTBALL_DATA_TOKEN") or "").strip()
    if not token:
        raise SystemExit("Secret FOOTBALL_DATA_TOKEN manquant (voir README).")
    history, upcoming = [], []
    for lg in LEAGUES:
        try:
            data = api(f"competitions/{lg['org']}/matches", token)
        except urllib.error.HTTPError as e:
            if e.code in (400, 401):
                raise SystemExit("Jeton football-data.org refusé : vérifiez le secret FOOTBALL_DATA_TOKEN.")
            print(f"[{lg['name']}] matchs indisponibles : {e}")
            continue
        except Exception as e:
            print(f"[{lg['name']}] matchs indisponibles : {e}")
            continue
        finished = []
        for f in data.get("matches", []):
            home, away = f["homeTeam"], f["awayTeam"]
            if not home.get("id") or not away.get("id"):
                continue
            m = {"id": str(f["id"]), "league": lg["name"], "date": f["utcDate"].replace("Z", "+00:00"),
                 "home": home.get("shortName") or home["name"], "away": away.get("shortName") or away["name"],
                 "home_id": home["id"], "away_id": away["id"],
                 "hg": f["score"]["fullTime"]["home"], "ag": f["score"]["fullTime"]["away"],
                 **{k: None for k in STAT_KEYS}}
            if f["status"] == "FINISHED" and m["hg"] is not None:
                finished.append(m)
            elif f["status"] in ("SCHEDULED", "TIMED"):
                if now < datetime.fromisoformat(m["date"]) <= now + timedelta(days=days):
                    upcoming.append(m)
        try:
            add_stats(finished, csv_stats(lg["csv"], now))
        except Exception as e:
            print(f"[{lg['name']}] corners/cartons/tirs indisponibles : {e}")
        history += finished
    return history, upcoming

def players(upcoming):
    """Meilleurs buteurs par équipe (identifiée par son numéro football-data.org)."""
    token = os.environ["FOOTBALL_DATA_TOKEN"].strip()
    out = {}
    for lg in LEAGUES:
        if not any(m["league"] == lg["name"] for m in upcoming):
            continue
        try:
            data = api(f"competitions/{lg['org']}/scorers?limit=100", token)
        except Exception as e:
            print(f"[{lg['name']}] buteurs indisponibles : {e}")
            continue
        for s in data.get("scorers", []):
            out.setdefault(s["team"]["id"], []).append(
                {"name": s["player"]["name"], "goals": s.get("goals") or 0})
    return out