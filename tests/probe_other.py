import sys, io, json
sys.path.insert(0, "scripts"); sys.path.insert(0, "tests/probe_src")
import sources as src
import teams_ja
out = io.StringIO()
def p(*a): print(*a, file=out)
for slug, key in (("ger.1", "Bayern"), ("nor.1", "Viking")):
    idx = src.espn_team_index(slug) or []
    cands = [(i, n) for i, n in idx if any(key.lower() in x.lower() for x in n)]
    p(slug, cands)
    for i, n in cands[:2]:
        for q in ("", "?season=2026", "?season=2025"):
            b, _ = src._get(f"{src.ESPN_BASE}/all/teams/{i}/schedule{q}")
            evs = b.get("events") or []
            p("  ", i, q, "season", json.dumps(b.get("season"))[:120], "req", json.dumps(b.get("requestedSeason"))[:120], "events", len(evs))
            for e in evs[:2]:
                c = (e.get("competitions") or [{}])[0]
                p("     ", e.get("date"), json.dumps(e.get("league"))[:200], ((c.get("status") or {}).get("type") or {}).get("completed"),
                  [((x.get("team") or {}).get("id"), (x.get("team") or {}).get("displayName")) for x in c.get("competitors", [])])
        p("   parsed", len(src.espn_team_results(i) or []))
open("tests/probe_out.txt", "w").write(out.getvalue())
