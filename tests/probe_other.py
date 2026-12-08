import json, io, urllib.request
out = io.StringIO()
def p(*a): print(*a, file=out)
def get(u):
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"_err": str(e)}
B = "https://site.api.espn.com/apis/site/v2/sports/soccer"
for lg, tid in (("bel.1", 570), ("all", 570), ("esp.1", 83), ("all", 83), ("uefa.champions", 83), ("eng.1", 360)):
    for q in ("", "?fixture=false", "?season=2026"):
        b = get(f"{B}/{lg}/teams/{tid}/schedule{q}")
        if "_err" in b:
            p(lg, tid, q, "ERR", b["_err"][:80]); continue
        evs = b.get("events") or []
        comps = {}
        for e in evs:
            lgname = ((e.get("league") or {}).get("abbreviation") or (e.get("league") or {}).get("name") or (e.get("seasonType") or {}).get("name"))
            comps[lgname] = comps.get(lgname, 0) + 1
        done = [e for e in evs if ((((e.get("competitions") or [{}])[0].get("status") or {}).get("type") or {}).get("completed"))]
        last = done[-3:] if done else []
        p(lg, tid, q, "events", len(evs), "done", len(done), comps, "keys", list(b.keys())[:8])
        for e in last:
            c = (e.get("competitions") or [{}])[0]
            p("    ", e.get("date"), e.get("name"), [(x.get("homeAway"), (x.get("team") or {}).get("displayName"), x.get("score")) for x in c.get("competitors", [])], (e.get("league") or {}).get("name"))
open("tests/probe_out.txt", "w").write(out.getvalue())
