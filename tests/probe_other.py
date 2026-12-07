import sys, json, io
from datetime import date, timedelta
sys.path.insert(0, "scripts")
import sources as src
out = io.StringIO()
def p(*a): print(*a, file=out)
for slug, key in (("gre.1", "AEK"), ("bel.1", "Brugge")):
    rows = src.espn_teams(slug) or []
    p(slug, "teams", len(rows), [r for r in rows if any(key.lower() in (x or "").lower() for x in r)])
    first = src._espn_day(slug) or {}
    lg = (first.get("leagues") or [{}])[0]
    p("  calendarType", lg.get("calendarType"), "cal sample", (lg.get("calendar") or [])[:3], "len", len(lg.get("calendar") or []))
    p("  cal days in window", sorted(d.isoformat() for d in (src._calendar_days(first) or []) if date(2026,11,20) <= d <= date(2026,12,20)))
    evs = src.espn_events(slug, date(2026, 11, 26), date(2026, 12, 20)) or []
    p("  events", len(evs))
    for e in evs:
        comp = (e.get("competitions") or [{}])[0]
        names = [((c.get("team") or {}).get("displayName")) for c in comp.get("competitors", [])]
        if any(key.lower() in (n or "").lower() for n in names):
            p("   ", e.get("date"), names, (((comp.get("status") or {}).get("type")) or {}).get("name"))
    for d in (date(2026,12,5), date(2026,12,6), date(2026,12,7)):
        b = src._espn_day(slug, d) or {}
        p("  day", d, [[((c.get("team") or {}).get("displayName")) for c in (ev.get("competitions") or [{}])[0].get("competitors", [])] for ev in b.get("events", [])])
for slug in ("bel.cup", "bel.croky", "gre.cup", "tur.cup", "tur.turkiye_kupasi", "nor.cup", "cze.1", "cze.first", "aze.1"):
    b = src._espn_day(slug)
    lg = ((b or {}).get("leagues") or [{}])[0]
    p("slug", slug, None if b is None else (lg.get("name"), lg.get("calendarType"), len(b.get("events", []) or [])))
open("tests/probe_out.txt", "w").write(out.getvalue())
print(out.getvalue())
