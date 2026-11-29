"""ESPN の日程データの返り方を確認する一時スクリプト（クレジット消費なし）。"""
import json, urllib.request
B = "https://site.api.espn.com/apis/site/v2/sports/soccer"
out = {}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "soccer-yosou/1.0"}), timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"_error": str(e)}
for slug in ["uefa.europa", "eng.league_cup", "esp.copa_del_rey"]:
    for q in ["dates=20261115-20261129", "dates=20261126", "dates=20261127", "dates=20261125", ""]:
        b = get(f"{B}/{slug}/scoreboard?{q}")
        evs = b.get("events", []) if isinstance(b, dict) else []
        out[f"{slug}?{q}"] = {"keys": list(b.keys())[:12] if isinstance(b, dict) else None, "error": b.get("_error") if isinstance(b, dict) else None,
                              "n": len(evs), "sample": [(e.get("date"), [((c.get("team") or {}).get("displayName"), (c.get("team") or {}).get("shortDisplayName")) for c in ((e.get("competitions") or [{}])[0].get("competitors") or [])],
                                                          (((e.get("competitions") or [{}])[0].get("status") or {}).get("type") or {}).get("name")) for e in evs[:4]],
                              "day": b.get("day") if isinstance(b, dict) else None}
b = get(f"{B}/eng.1/teams/349/schedule")
out["team_schedule_keys"] = list(b.keys())[:15] if isinstance(b, dict) else None
out["team_schedule_n"] = len(b.get("events", [])) if isinstance(b, dict) else None
out["team_schedule_sample"] = [(e.get("date"), (e.get("league") or {}).get("abbreviation") if isinstance(e.get("league"), dict) else None, e.get("name")) for e in (b.get("events", []) if isinstance(b, dict) else [])[-6:]]
json.dump(out, open("docs/data/espn_probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:3000])
