import sys, io
sys.path.insert(0, "scripts"); sys.path.insert(0, "tests/probe_src")
import update as u
from config import OTHER_LEAGUES, LEAGUES
out = io.StringIO()
def p(*a): print(*a, file=out)
big5 = [u.ESPN_SLUG[lg[0]] for lg in LEAGUES if lg[1] in ("PL", "PD", "SA", "BL1", "FL1")]
scope = big5 + [x[0] for x in OTHER_LEAGUES]
names = ["Club Brugge", "Napoli", "AEK Athens", "Galatasaray", "Sporting Lisbon", "Viking FK", "Feyenoord", "Inter Milan", "Paris Saint Germain", "Bayern Munich", "Manchester United", "Slavia Praha"]
u.build_results({n: scope for n in names})
for n in names:
    rows = u.RESULTS.get(n)
    p(n, None if rows is None else len(rows))
    for r in (rows or [])[-6:]:
        p("   ", r["when"].isoformat()[:16], r["label"], r["slug"], "H" if r["home"] else "A", r["gf"], "-", r["ga"], r["opp"], "PK" if r["pso"] else "")
open("tests/probe_out.txt", "w").write(out.getvalue())
