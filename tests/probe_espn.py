"""ESPN の各国リーグ・カップの slug が使えるか確かめる（使い捨て・Odds API は使わない）。"""
import json, sys, urllib.request
from datetime import date, timedelta
sys.path.insert(0, "scripts")
UA = {"User-Agent": "Mozilla/5.0"}
def get(slug, d=None):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard" + (f"?dates={d:%Y%m%d}" if d else "")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.status, json.loads(r.read().decode())
    except Exception as e:
        return str(e)[:40], None
LEAGUES = "por.1 ned.1 sco.1 tur.1 bel.1 gre.1 aut.1 sui.1 den.1 nor.1 swe.1 cze.1 cro.1 srb.1 ukr.1 pol.1 rou.1 hun.1 isr.1 cyp.1 bul.1 svk.1 svn.1 kaz.1 aze.1 fin.1 irl.1 nir.1 rus.1 mlt.1".split()
CUPS = ("por.taca.portugal por.taca por.league_cup por.cup ned.cup sco.tennents sco.cis sco.fa sco.league_cup tur.cup tur.turkish_cup bel.cup bel.croky_cup "
        "gre.cup aut.cup sui.cup den.cup nor.cup swe.cup cze.cup ukr.cup pol.cup rou.cup").split()
today = date.today()
out = []
for slug in LEAGUES + CUPS:
    st, d = get(slug)
    if not d:
        out.append(f"{slug}: {st}"); continue
    lg = (d.get("leagues") or [{}])[0]
    cal = lg.get("calendar") or []
    days = []
    for c in cal:
        s = c if isinstance(c, str) else (c.get("startDate") if isinstance(c, dict) else None)
        if s: days.append(s[:10])
    near = [x for x in days if (today - timedelta(days=12)).isoformat() <= x <= (today + timedelta(days=12)).isoformat()]
    teams = []
    for e in (d.get("events") or [])[:2]:
        for c in (e.get("competitions") or [{}])[0].get("competitors", []):
            teams.append((c.get("team") or {}).get("displayName"))
    out.append(f"{slug}: {st} name={lg.get('name')!r} calType={lg.get('calendarType')} cal={len(days)} near={near[:8]} events={len(d.get('events') or [])} {teams[:4]}")
# 今日の CL の非5大リーグのクラブが国内リーグで出ているか（例）
for slug, day in (("nor.1", today - timedelta(days=2)), ("ned.1", today - timedelta(days=2)), ("tur.1", today - timedelta(days=2)), ("por.1", today - timedelta(days=2)), ("cze.1", today - timedelta(days=2))):
    st, d = get(slug, day)
    names = [(c.get("team") or {}).get("displayName") for e in ((d or {}).get("events") or []) for c in (e.get("competitions") or [{}])[0].get("competitors", [])]
    out.append(f"day {slug} {day}: {st} {names[:12]}")
open("tests/probe_out.txt", "w").write("\n".join(out))
print("\n".join(out))
