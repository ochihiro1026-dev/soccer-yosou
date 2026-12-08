import sys, io
from datetime import datetime, timezone
sys.path.insert(0, "scripts"); sys.path.insert(0, "tests/probe_src")
import update as u
from config import OTHER_LEAGUES, LEAGUES
out = io.StringIO()
def p(*a): print(*a, file=out)
big5 = [u.ESPN_SLUG[lg[0]] for lg in LEAGUES if lg[1] in ("PL", "PD", "SA", "BL1", "FL1")]
scope = big5 + [x[0] for x in OTHER_LEAGUES]
names = ["Club Brugge", "Napoli", "Viking FK", "Bayern Munich", "Barcelona", "Manchester City", "Villarreal", "RB Leipzig", "Aston Villa", "AS Roma", "Slavia Praha"]
u.build_results({n: scope for n in names}, datetime.now(timezone.utc))
for n in names:
    rows = u.RESULTS.get(n)
    p(n, None if rows is None else len(rows))
    for r in (rows or [])[-5:]:
        p("   ", r["when"].isoformat()[:16], r["label"], "H" if r["home"] else "A", r["gf"], "-", r["ga"], r["opp"], "PK" if r["pso"] else "")
open("tests/probe_out.txt", "w").write(out.getvalue())
