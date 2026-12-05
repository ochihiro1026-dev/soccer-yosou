"""Python と JavaScript（サイト）の計算が一致するか確認する。"""
import json, os, subprocess, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import analysis as an, jp_handicap as jh
d = json.load(open(os.path.join(os.path.dirname(__file__), "..", "docs", "data", "latest.json")))
random.seed(1)
cases = []
for m in d["matches"]:
    for k in sorted({m["line"]["est"], m["line"]["est"] + 4, m["line"]["est"] + 8, max(0, m["line"]["est"] - 3), random.randint(0, 60)}):
        for actual in (False, True):
            ctx = dict(m["ctx"]); ctx["fav_concern"] = random.random() < 0.3; ctx["dog_strong"] = random.random() < 0.5; ctx["back_ng"] = random.choice([0, 0, 1]); ctx["fav_w"] = random.choice([None, 0, 1, 2, 3, 4]); ctx["dog_w"] = random.choice([None, 0, 1, 2, 3])
            ctx["fav_home"] = random.random() < 0.6; ctx["fav_rest"] = random.choice([None, 2, 3, 4, 7, 14]); ctx["dog_rest"] = random.choice([None, 3, 4, 7, 14])
            ctx["fav_euro_gap"] = random.choice([None, None, 3, 4, 5]); ctx["fav_euro_comp"] = random.choice(["CL", "EL"]); ctx["cup"] = random.random() < 0.15
            ctx["k_fair"] = m["line"]["fair"]; ctx["intl_after"] = random.random() < 0.15; ctx["fav_rested"] = random.choice([None, False, True])
            ctx["league"] = random.choice([ctx.get("league"), "PL", "EL", "CDR"])
            r = an.rate(m["margin"], k, ctx, actual, 1.90)
            cases.append({"dist": m["margin"], "k": k, "ctx": ctx, "actual": actual,
                          "py": {"side": r["side"], "stars": r["stars"], "ds": r["dashi_stars"], "bs": r["back_stars"], "reasons": r["reasons"],
                                 "we": round(r["dashi"]["win_equiv"], 6), "get": round(r["dashi"]["get"], 6), "label": jh.label(k)}})
js = r"""
const JH = require('./docs/js/handicap.js'); const cases = JSON.parse(require('fs').readFileSync(0,'utf8'));
let bad = 0;
for (const c of cases) { const r = JH.rate(c.dist, c.k, c.ctx, c.actual, 1.90);
  const js = {side:r.side, stars:r.stars, ds:r.dashi_stars, bs:r.back_stars, reasons:r.reasons, we:+r.dashi.win_equiv.toFixed(6), get:+r.dashi.get.toFixed(6), label: JH.label(c.k)};
  for (const key of Object.keys(js)) { if (JSON.stringify(js[key]) !== JSON.stringify(c.py[key]) && !(typeof js[key]==='number' && Math.abs(js[key]-c.py[key])<1e-4)) { bad++; if (bad<5) console.log('MISMATCH', key, JSON.stringify(js[key]), JSON.stringify(c.py[key])); } }
  if (JH.parse(JH.label(c.k)) !== c.k) bad++;
}
console.log(cases.length + ' cases, mismatches: ' + bad); process.exit(bad ? 1 : 0);
"""
p = subprocess.run(["node", "-e", js], input=json.dumps(cases), capture_output=True, text=True, cwd=os.path.join(os.path.dirname(__file__), ".."))
print(p.stdout.strip(), p.stderr.strip())
sys.exit(p.returncode)
