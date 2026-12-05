"""欠場情報の無料データ源が GitHub Actions から取れるか確かめる（使い捨て）。"""
import collections, json, urllib.request, traceback
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json"}
out = []
def get(url, extra=None):
    req = urllib.request.Request(url, headers={**UA, **(extra or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode("utf-8"))
def probe(name, fn):
    try:
        out.append(f"== {name}\n{fn()}")
    except Exception as e:
        out.append(f"== {name}\nERROR {type(e).__name__}: {str(e)[:300]}")
def fpl():
    st, d = get("https://fantasy.premierleague.com/api/bootstrap-static/")
    els = d["elements"]
    c = collections.Counter(e["status"] for e in els)
    cur = [e for e in d["events"] if e.get("is_current")]
    bad = [e for e in els if e["status"] != "a"][:12]
    s = [f"status {st} players {len(els)} statuses {dict(c)} current_gw {cur[0]['id'] if cur else None} keys {sorted(els[0].keys())[:80]}"]
    for e in bad:
        s.append(f"  {e['web_name']} t{e['team']} {e['status']} cop={e['chance_of_playing_next_round']} min={e['minutes']} g={e['goals_scored']} added={e['news_added']} news={e['news']}")
    pid = bad[0]["id"]
    st2, h = get(f"https://fantasy.premierleague.com/api/element-summary/{pid}/")
    hist = h.get("history", [])
    s.append(f"element-summary {st2} keys {list(h.keys())} hist {len(hist)} last {[(x['round'], x['minutes'], x['kickoff_time']) for x in hist[-4:]]}")
    s.append("teams " + ", ".join(f"{t['id']}:{t['name']}" for t in d["teams"]))
    return "\n".join(s)
def laliga():
    res = []
    for v in ("v3", "v4"):
        try:
            st, d = get(f"https://api-fantasy.llt-services.com/api/{v}/players?x-lang=es")
            arr = d if isinstance(d, list) else d.get("data") or d.get("players") or []
            c = collections.Counter(str(p.get("playerStatus")) for p in arr)
            ex = [p for p in arr if p.get("playerStatus") not in ("ok", None)][:5]
            res.append(f"{v}: status {st} n={len(arr)} statuses {dict(c)} keys {sorted(arr[0].keys()) if arr else None}")
            for p in ex:
                res.append(f"   {p.get('nickname') or p.get('name')} {p.get('playerStatus')} team={(p.get('team') or {}).get('name')}")
            if arr:
                try:
                    st3, det = get(f"https://api-fantasy.llt-services.com/api/{v}/player/{ex[0]['id'] if ex else arr[0]['id']}?x-lang=es")
                    res.append(f"   detail {st3} keys {sorted(det.keys())[:60]} injury? {json.dumps({k: det[k] for k in det if 'injur' in k.lower() or 'status' in k.lower()}, ensure_ascii=False)[:400]}")
                except Exception as e:
                    res.append(f"   detail ERROR {e}")
        except Exception as e:
            res.append(f"{v}: ERROR {type(e).__name__}: {str(e)[:200]}")
    return "\n".join(res)
def espn():
    res = []
    st, d = get("https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/teams/86/roster")
    ath = d.get("athletes", [])
    inj = [a for a in ath if a.get("injuries")]
    res.append(f"roster {st} n={len(ath)} with injuries={len(inj)} sample={json.dumps(inj[0]['injuries'], ensure_ascii=False)[:300] if inj else None} status_sample={[a.get('status') for a in ath[:2]]}")
    try:
        st, d = get("https://sports.core.api.espn.com/v2/sports/soccer/leagues/esp.1/teams/86/injuries")
        res.append(f"core injuries {st} count={d.get('count')} {json.dumps(d, ensure_ascii=False)[:300]}")
    except Exception as e:
        res.append(f"core injuries ERROR {e}")
    st, sb = get("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard")
    evs = sb.get("events", [])
    if evs:
        st, sm = get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event={evs[0]['id']}")
        res.append(f"summary keys {sorted(sm.keys())} injuries={json.dumps(sm.get('injuries'), ensure_ascii=False)[:500]}")
    return "\n".join(res)
probe("FPL", fpl); probe("LaLiga Fantasy", laliga); probe("ESPN", espn)
open("tests/probe_out.txt", "w").write("\n".join(out))
print("\n".join(out))
