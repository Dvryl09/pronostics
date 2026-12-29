"""Modèle statistique : forces attaque/défense pondérées par la forme + lois de comptage."""
import math
from datetime import datetime

HALF_LIFE = 60      # jours : un match vieux de 60 jours pèse moitié moins
SHRINK = 5.0        # nombre de matchs "moyens" ajoutés pour stabiliser les petits échantillons
MIN_MATCHES = 5     # matchs minimum par équipe pour publier un pronostic
KINDS = {"goals": ("hg", "ag"), "corners": ("hc", "ac"), "cards": ("hcards", "acards"), "sot": ("hst", "ast")}
LINES = {"goals": [1.5, 2.5, 3.5], "corners": [8.5, 9.5, 10.5], "cards": [3.5, 4.5, 5.5], "sot": [7.5, 8.5, 9.5]}

def pmf(k, mean, var):
    """Poisson, ou binomiale négative si les données sont plus dispersées (corners, cartons)."""
    if var <= mean * 1.02:
        return math.exp(k * math.log(mean) - mean - math.lgamma(k + 1))
    r = mean * mean / (var - mean)
    p = r / (r + mean)
    return math.exp(math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
                    + r * math.log(p) + k * math.log(1 - p))

def over(line, mean, var):
    return max(0.0, 1.0 - sum(pmf(k, mean, var) for k in range(int(line) + 1)))

def league_stats(matches, kind):
    h, a = KINDS[kind]
    rows = [(m[h], m[a]) for m in matches if m[h] is not None and m[a] is not None]
    if len(rows) < 20:
        return None
    totals = [x + y for x, y in rows]
    mean = sum(totals) / len(totals)
    var = sum((t - mean) ** 2 for t in totals) / (len(totals) - 1)
    return {"home": sum(x for x, _ in rows) / len(rows), "away": sum(y for _, y in rows) / len(rows),
            "disp": max(var / mean, 1.0) if mean else 1.0,
            "base": {l: sum(t > l for t in totals) / len(totals) for l in LINES[kind]}}

def strength(matches, team, kind, lg, now):
    """(attaque, défense) relatives à la moyenne du championnat (1.0 = moyen)."""
    h, a = KINDS[kind]
    scored = conceded = exp_for = exp_against = 0.0
    n = 0
    for m in matches:
        if team not in (m["home"], m["away"]) or m[h] is None or m[a] is None:
            continue
        age = max((now - datetime.fromisoformat(m["date"])).days, 0)
        w = 0.5 ** (age / HALF_LIFE)
        at_home = m["home"] == team
        scored += w * m[h if at_home else a]
        conceded += w * m[a if at_home else h]
        exp_for += w * lg["home" if at_home else "away"]
        exp_against += w * lg["away" if at_home else "home"]
        n += 1
    avg = (lg["home"] + lg["away"]) / 2
    att = (scored + SHRINK * avg) / (exp_for + SHRINK * avg)
    dfn = (conceded + SHRINK * avg) / (exp_against + SHRINK * avg)
    return att, dfn, n

def expected(matches, home, away, kind, lg, now):
    ha, hd, n1 = strength(matches, home, kind, lg, now)
    aa, ad, n2 = strength(matches, away, kind, lg, now)
    return lg["home"] * ha * ad, lg["away"] * aa * hd, min(n1, n2)

def goal_markets(lh, la):
    grid = [(i, j, pmf(i, lh, lh) * pmf(j, la, la)) for i in range(11) for j in range(11)]
    total = sum(p for *_, p in grid)
    prob = lambda cond: sum(p for i, j, p in grid if cond(i, j)) / total
    best = max(grid, key=lambda x: x[2])
    return {"home": prob(lambda i, j: i > j), "draw": prob(lambda i, j: i == j),
            "away": prob(lambda i, j: i < j), "btts": prob(lambda i, j: i and j),
            "score": f"{best[0]}-{best[1]}",
            "over": {str(l): prob(lambda i, j: i + j > l) for l in LINES["goals"]}}

def scorer_list(players, team_id, team, lam, team_goals):
    out = []
    for p in players.get(team_id, []):
        if p["goals"] > 0:
            share = min(p["goals"] / (team_goals + 4), 0.6)  # part des buts de l'équipe
            out.append({"name": p["name"], "team": team, "prob": 1 - math.exp(-lam * share)})
    return out

def predict(match, history, players, now):
    past = [m for m in history if m["league"] == match["league"]]
    goals_lg = league_stats(past, "goals")
    if not goals_lg:
        return None
    home, away = match["home"], match["away"]
    lh, la, n = expected(past, home, away, "goals", goals_lg, now)
    if n < MIN_MATCHES:
        return None
    out = {"id": match["id"], "league": match["league"], "date": match["date"], "home": home, "away": away,
           "xg": [lh, la], "goals": goal_markets(lh, la), "sample": n, "base": {}}
    out["base"]["goals"] = goals_lg["base"]
    out["base"]["btts"] = sum(m["hg"] > 0 and m["ag"] > 0 for m in past) / len(past)
    for kind in ("corners", "cards", "sot"):
        lg = league_stats(past, kind)
        if not lg:
            continue
        x, y, k = expected(past, home, away, kind, lg, now)
        if k < MIN_MATCHES:
            continue
        mean = x + y
        out[kind] = {"home": x, "away": y, "total": mean,
                     "over": {str(l): over(l, mean, mean * lg["disp"]) for l in LINES[kind]}}
        out["base"][kind] = lg["base"]
    scorers = []
    for team, tid, lam in ((home, match["home_id"], lh), (away, match["away_id"], la)):
        tg = sum(m["hg"] if m["home_id"] == tid else m["ag"]
                 for m in past if tid in (m["home_id"], m["away_id"]))
        scorers += scorer_list(players, tid, team, lam, tg)
    out["scorers"] = sorted(scorers, key=lambda p: -p["prob"])[:6]
    return out

LABELS = {"goals": "buts", "corners": "corners", "cards": "cartons", "sot": "tirs cadrés"}

def candidates(p):
    g, name = p["goals"], f"{p['home']} – {p['away']}"
    def pick(market, side, line, label, prob, base):
        return {"match_id": p["id"], "match": name, "date": p["date"], "league": p["league"],
                "market": market, "side": side, "line": line, "label": label, "prob": prob,
                "edge": prob - base, "result": None}
    yield pick("btts", "yes", None, "Les deux équipes marquent : OUI", g["btts"], p["base"]["btts"])
    yield pick("btts", "no", None, "Les deux équipes marquent : NON", 1 - g["btts"], 1 - p["base"]["btts"])
    for kind, word in LABELS.items():
        if kind not in p:
            continue
        for line, prob in p[kind]["over"].items():
            base = p["base"][kind][float(line)]
            yield pick(kind, "over", float(line), f"Plus de {line} {word}", prob, base)
            yield pick(kind, "under", float(line), f"Moins de {line} {word}", 1 - prob, 1 - base)

def top5(predictions, min_prob=0.60):
    """Meilleurs choix : probables ET au-dessus de la fréquence habituelle du championnat.
    Un seul pronostic par match."""
    best = []
    for p in predictions:
        ok = [c for c in candidates(p) if min_prob <= c["prob"] <= 0.90]
        if ok:
            best.append(max(ok, key=lambda c: c["prob"] + 2 * c["edge"]))
    return sorted(best, key=lambda c: -(c["prob"] + 2 * c["edge"]))[:5]

def grade(pick, m):
    """True/False si le résultat est connu, sinon None."""
    if pick["market"] == "btts":
        yes = m["hg"] > 0 and m["ag"] > 0
        return yes if pick["side"] == "yes" else not yes
    h, a = KINDS[pick["market"]]
    if m[h] is None or m[a] is None:
        return None
    total = m[h] + m[a]
    return total > pick["line"] if pick["side"] == "over" else total < pick["line"]