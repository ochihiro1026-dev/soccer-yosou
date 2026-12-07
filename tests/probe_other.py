"""今日の CL のうち5大リーグ以外のクラブについて、ESPN から国内日程が取れるか試す（使い捨て・Odds API は使わない）。"""
import json, sys
from datetime import datetime
sys.path.insert(0, "scripts")
import update as up
import teams_ja
from config import JST
d = json.load(open("docs/data/latest.json", encoding="utf-8"))
others = {}
for m in d["matches"]:
    if m["league"] not in ("CL", "EL"):
        continue
    for s in ("home", "away"):
        t = m[s]
        if (t.get("rest") or 0) >= 10 or t.get("rest") is None:
            others["x:" + teams_ja.norm(t["name_en"])] = (t["name_en"], {"name": t.get("fd_name") or t["name_en"]})
cal = {}
now = datetime.now(JST)
unc = up.add_other_domestic(cal, others, now)
out = [f"others: {[v[0] for v in others.values()]}", f"uncovered: {[others[u][0] for u in unc]}"]
for tid, (nm, t) in others.items():
    days = cal.get(tid) or []
    out.append(f"{nm}: " + ", ".join(f"{x[0].astimezone(JST):%m/%d %H:%M} {x[1]}" for x in days))
open("tests/probe_out.txt", "w").write("\n".join(out))
print("\n".join(out))
