"""The Odds API の大会一覧（無料エンドポイントのみ。クレジット消費なし）。"""
import json, os, urllib.request
K = os.environ["ODDS_API_KEY"]
def get(u):
    try:
        with urllib.request.urlopen(u, timeout=20) as r:
            return json.loads(r.read().decode()), dict(r.headers)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}, {}
sports, h = get(f"https://api.the-odds-api.com/v4/sports?all=true&apiKey={K}")
soc = [s for s in sports if isinstance(s, dict) and s.get("group", "").lower().startswith("soccer")] if isinstance(sports, list) else sports
out = {"soccer": [(s["key"], s["title"], s.get("active")) for s in soc] if isinstance(soc, list) else soc, "remaining": h.get("x-requests-remaining") or h.get("X-Requests-Remaining")}
for key in [s[0] for s in out["soccer"] if any(w in s[0] for w in ("cup", "copa", "pokal", "coppa", "fa_"))] if isinstance(out["soccer"], list) else []:
    ev, _ = get(f"https://api.the-odds-api.com/v4/sports/{key}/events?apiKey={K}")
    out[key] = [(e.get("commence_time"), e.get("home_team"), e.get("away_team")) for e in ev][:40] if isinstance(ev, list) else ev
json.dump(out, open("docs/data/odds_probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:2000])
# run 1
