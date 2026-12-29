"""Point d'entrée : récupère les données, calcule, écrit data.json et history.json."""
import json, os
from datetime import datetime, timedelta, timezone
import model, providers

def read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default

def write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

def main():
    days = int(os.environ.get("DAYS_AHEAD") or 7)
    now = datetime.now(timezone.utc)

    history, upcoming = providers.load(now, days)
    if not history:
        raise SystemExit("Aucun résultat récupéré : on garde l'ancien site.")
    players = providers.players(upcoming) if upcoming else {}
    preds = [p for p in (model.predict(m, history, players, now) for m in upcoming) if p]
    preds.sort(key=lambda p: p["date"])

    # Top 5 du premier jour qui a des matchs, figé une fois publié (bilan honnête)
    log = read("history.json", [])
    day, top = None, []
    if preds:
        day = preds[0]["date"][:10]
        stored = next((d for d in log if d["day"] == day), None)
        if stored:
            top = stored["picks"]
        else:
            top = model.top5([p for p in preds if p["date"].startswith(day)])
            if top:
                log.append({"day": day, "picks": top})

    finished = {m["id"]: m for m in history}
    for entry in log:
        for pick in entry["picks"]:
            if pick["result"] is None and pick["match_id"] in finished:
                pick["result"] = model.grade(pick, finished[pick["match_id"]])
    log = log[-90:]
    done = [p["result"] for e in log for p in e["picks"] if p["result"] is not None]

    write("history.json", log)
    write("data.json", {"updated": now.isoformat(), "source": "football-data.org · football-data.co.uk", "day": day, "top5": top,
                        "matches": preds, "record": {"won": sum(done), "total": len(done)}})
    print(f"{len(history)} résultats, {len(preds)} matchs analysés, {len(top)} choix au top.")

if __name__ == "__main__":
    main()