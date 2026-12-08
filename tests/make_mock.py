"""オフラインテスト用の擬似データ（The Odds API / football-data.org の形式）を作る。"""
import json
import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone

random.seed(7)
OUT = sys.argv[1] if len(sys.argv) > 1 else "tests/mock"
os.makedirs(OUT, exist_ok=True)
UTC = timezone.utc

# (fd name, fd short, odds api name, strength)
PL = [("Arsenal FC", "Arsenal", "Arsenal", 1.9), ("Manchester City FC", "Man City", "Manchester City", 1.85),
      ("Liverpool FC", "Liverpool", "Liverpool", 1.7), ("Chelsea FC", "Chelsea", "Chelsea", 1.5),
      ("Brighton & Hove Albion FC", "Brighton Hove", "Brighton and Hove Albion", 1.2),
      ("Newcastle United FC", "Newcastle", "Newcastle United", 1.25), ("Aston Villa FC", "Aston Villa", "Aston Villa", 1.2),
      ("Tottenham Hotspur FC", "Tottenham", "Tottenham Hotspur", 1.1), ("Manchester United FC", "Man United", "Manchester United", 1.1),
      ("AFC Bournemouth", "Bournemouth", "Bournemouth", 1.05), ("Brentford FC", "Brentford", "Brentford", 1.0),
      ("Fulham FC", "Fulham", "Fulham", 0.95), ("Crystal Palace FC", "Crystal Palace", "Crystal Palace", 0.95),
      ("Everton FC", "Everton", "Everton", 0.9), ("Nottingham Forest FC", "Nottingham", "Nottingham Forest", 0.9),
      ("West Ham United FC", "West Ham", "West Ham United", 0.85), ("Leeds United FC", "Leeds United", "Leeds United", 0.8),
      ("Sunderland AFC", "Sunderland", "Sunderland", 0.75), ("Hull City AFC", "Hull City", "Hull City", 0.7),
      ("Coventry City FC", "Coventry", "Coventry City", 0.65)]
PD = [("Real Madrid CF", "Real Madrid", "Real Madrid", 2.0), ("FC Barcelona", "Barça", "Barcelona", 2.0),
      ("Club Atlético de Madrid", "Atleti", "Atlético Madrid", 1.6), ("Athletic Club", "Athletic", "Athletic Bilbao", 1.3),
      ("Villarreal CF", "Villarreal", "Villarreal", 1.3), ("Real Sociedad de Fútbol", "Real Sociedad", "Real Sociedad", 1.15),
      ("Real Betis Balompié", "Real Betis", "Real Betis", 1.15), ("RC Celta de Vigo", "Celta", "Celta Vigo", 1.0),
      ("CA Osasuna", "Osasuna", "CA Osasuna", 0.95), ("Valencia CF", "Valencia", "Valencia", 0.9),
      ("Sevilla FC", "Sevilla FC", "Sevilla", 0.95), ("Getafe CF", "Getafe", "Getafe", 0.85),
      ("Girona FC", "Girona", "Girona", 0.9), ("Rayo Vallecano de Madrid", "Rayo Vallecano", "Rayo Vallecano", 0.9),
      ("RCD Espanyol de Barcelona", "Espanyol", "Espanyol", 0.85), ("Deportivo Alavés", "Alavés", "Alavés", 0.8),
      ("RCD Mallorca", "Mallorca", "Mallorca", 0.8), ("Levante UD", "Levante", "Levante", 0.75),
      ("RC Deportivo La Coruña", "Deportivo", "Deportivo La Coruña", 0.8), ("Real Racing Club de Santander", "Racing", "Racing Santander", 0.75)]
SA = [("FC Internazionale Milano", "Inter", "Inter Milan", 1.8), ("SSC Napoli", "Napoli", "Napoli", 1.6),
      ("AS Roma", "Roma", "AS Roma", 1.5), ("AC Milan", "Milan", "AC Milan", 1.5), ("Juventus FC", "Juventus", "Juventus", 1.45),
      ("Como 1907", "Como 1907", "Como", 1.35), ("SS Lazio", "Lazio", "Lazio", 1.35), ("Atalanta BC", "Atalanta", "Atalanta", 1.3),
      ("Bologna FC 1909", "Bologna", "Bologna", 1.2), ("ACF Fiorentina", "Fiorentina", "Fiorentina", 1.0),
      ("Torino FC", "Torino", "Torino", 0.95), ("Udinese Calcio", "Udinese", "Udinese", 0.9), ("Genoa CFC", "Genoa", "Genoa", 0.85),
      ("US Sassuolo Calcio", "Sassuolo", "Sassuolo", 0.85), ("Cagliari Calcio", "Cagliari", "Cagliari", 0.8),
      ("US Lecce", "Lecce", "Lecce", 0.75), ("Parma Calcio 1913", "Parma", "Parma", 0.8), ("AC Monza", "Monza", "Monza", 0.75),
      ("Venezia FC", "Venezia", "Venezia", 0.7), ("Frosinone Calcio", "Frosinone", "Frosinone", 0.7)]

LEAGUE_DEF = {"PL": (PL, "soccer_epl", 2000), "PD": (PD, "soccer_spain_la_liga", 3000), "SA": (SA, "soccer_italy_serie_a", 4000)}


def pois(lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


def odds_from(sh, sa):
    lh, la = 1.45 * sh / sa ** 0.6 * 0.85, 1.15 * sa / sh ** 0.6 * 0.85
    h = d = a = o = 0.0
    for i in range(11):
        for j in range(11):
            p = math.exp(-lh) * lh ** i / math.factorial(i) * math.exp(-la) * la ** j / math.factorial(j)
            h += p * (i > j)
            d += p * (i == j)
            a += p * (i < j)
            o += p * (i + j >= 3)
    return h, d, a, o, lh, la


def books_for(home, away, sh, sa):
    h, d, a, o, _, _ = odds_from(sh, sa)
    d *= 1.06
    s = h + d + a
    h, d, a = h / s, d / s, a / s
    books = []
    for key, title, margin in [("pinnacle", "Pinnacle", 1.025), ("williamhill", "William Hill", 1.06),
                               ("unibet_eu", "Unibet", 1.055), ("betfair_ex_eu", "Betfair", 1.02), ("marathonbet", "Marathon Bet", 1.05)]:
        j = lambda: random.uniform(0.98, 1.02)  # noqa: E731
        mk = [{"key": "h2h", "last_update": "2026-11-29T08:40:00Z", "outcomes": [
            {"name": home, "price": round(1 / (h * margin) * j(), 2)}, {"name": "Draw", "price": round(1 / (d * margin) * j(), 2)},
            {"name": away, "price": round(1 / (a * margin) * j(), 2)}]}]
        if key in ("pinnacle", "unibet_eu"):
            mk.append({"key": "totals", "outcomes": [{"name": "Over", "price": round(1 / (o * margin), 2), "point": 2.5},
                                                     {"name": "Under", "price": round(1 / ((1 - o) * margin), 2), "point": 2.5}]})
        books.append({"key": key, "title": title, "markets": mk})
    return books


def write(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


season_start = datetime(2026, 8, 15, 14, 0, tzinfo=UTC)
slates = {13: datetime(2026, 11, 28, 12, 0, tzinfo=UTC), 14: datetime(2026, 11, 29, 12, 0, tzinfo=UTC)}

for code, (teams, sport, base_id) in LEAGUE_DEF.items():
    n = len(teams)
    ids = [base_id + i for i in range(n)]
    order = list(range(n))
    matches, events, odds_events = [], [], []
    mid = base_id * 100
    for md in range(1, 15):
        random.shuffle(order)
        pairs = [(order[i], order[i + 1]) for i in range(0, n, 2)]
        day = slates.get(md, season_start + timedelta(days=7 * (md - 1)))
        if md == 12:
            day = datetime(2026, 11, 22, 14, 0, tzinfo=UTC)  # 代表ウィーク（11/9-17）明け
        for gi, (hi, ai) in enumerate(pairs):
            ko = day + timedelta(hours=[0, 2.5, 4.5, 7.75][gi % 4])
            th, ta = teams[hi], teams[ai]
            mid += 1
            fin = md <= 13
            score = None
            if fin:
                _, _, _, _, lh, la = odds_from(th[3], ta[3])
                hg, ag = pois(lh), pois(la)
                score = {"winner": None, "duration": "REGULAR", "fullTime": {"home": hg, "away": ag}}
            matches.append({"id": mid, "utcDate": ko.strftime("%Y-%m-%dT%H:%M:%SZ"), "status": "FINISHED" if fin else "TIMED",
                            "matchday": md, "homeTeam": {"id": ids[hi], "name": th[0], "shortName": th[1]},
                            "awayTeam": {"id": ids[ai], "name": ta[0], "shortName": ta[1]},
                            "score": score or {"fullTime": {"home": None, "away": None}},
                            "referees": [{"id": 1, "name": random.choice(["Michael Oliver", "Anthony Taylor", "Jesús Gil Manzano", "Daniele Orsato", "Felix Zwayer"]), "type": "REFEREE"}]})
            if md in (13, 14):
                eid = f"ev{code}{md}{gi}"
                ev = {"id": eid, "sport_key": sport, "commence_time": ko.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "home_team": th[2], "away_team": ta[2]}
                events.append(ev)
                odds_events.append({**ev, "bookmakers": books_for(th[2], ta[2], th[3], ta[3])})
    # standings
    tab = {i: {"p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "h": [0, 0, 0, 0, 0, 0], "a": [0, 0, 0, 0, 0, 0]} for i in ids}
    for m in matches:
        if m["status"] != "FINISHED" or m["utcDate"] >= "2026-11-28":
            continue
        hg, ag = m["score"]["fullTime"]["home"], m["score"]["fullTime"]["away"]
        for tid, gf, ga, ven in ((m["homeTeam"]["id"], hg, ag, "h"), (m["awayTeam"]["id"], ag, hg, "a")):
            t = tab[tid]
            t["p"] += 1
            t["gf"] += gf
            t["ga"] += ga
            r = "w" if gf > ga else "d" if gf == ga else "l"
            t[r] += 1
            v = t[ven]
            v[0] += 1
            v[1 + "wdl".index(r)] += 1
            v[4] += gf
            v[5] += ga

    def table(kind):
        rows = []
        for i, tid in enumerate(ids):
            t = tab[tid]
            if kind == "TOTAL":
                p, w, d, l, gf, ga = t["p"], t["w"], t["d"], t["l"], t["gf"], t["ga"]
            else:
                p, w, d, l, gf, ga = t["h" if kind == "HOME" else "a"]
            rows.append({"team": {"id": tid, "name": teams[i][0], "shortName": teams[i][1]}, "playedGames": p, "won": w,
                         "draw": d, "lost": l, "points": 3 * w + d, "goalsFor": gf, "goalsAgainst": ga})
        rows.sort(key=lambda r: (-r["points"], -(r["goalsFor"] - r["goalsAgainst"])))
        for pos, r in enumerate(rows, 1):
            r["position"] = pos
        return {"stage": "REGULAR_SEASON", "type": kind, "table": rows}

    write(f"fd_competitions_{code}_standings.json", {"standings": [table("TOTAL"), table("HOME"), table("AWAY")]})
    write(f"fd_competitions_{code}_matches.json", {"matches": matches})
    write(f"events_{sport}.json", events)
    write(f"odds_{sport}.json", odds_events)

# EL（football-data 無し → Odds API の scores で結果確認）
el = [("Aston Villa", "Fenerbahce", 1.3, 1.0), ("Celtic", "Real Betis", 1.0, 1.15), ("FC Porto", "Nottingham Forest", 1.25, 0.95)]
ev_el, odds_el, scores_el = [], [], []
for i, (h, a, sh, sa) in enumerate(el):
    ko = datetime(2026, 11, 27, 17, 45, tzinfo=UTC) + timedelta(hours=3 * (i % 2))
    ev = {"id": f"evEL{i}", "sport_key": "soccer_uefa_europa_league", "commence_time": ko.strftime("%Y-%m-%dT%H:%M:%SZ"), "home_team": h, "away_team": a}
    ev_el.append(ev)
    odds_el.append({**ev, "bookmakers": books_for(h, a, sh, sa)})
    scores_el.append({"id": f"evEL{i}", "completed": True, "home_team": h, "away_team": a,
                      "scores": [{"name": h, "score": str(random.randint(0, 3))}, {"name": a, "score": str(random.randint(0, 2))}]})
write("events_soccer_uefa_europa_league.json", ev_el)
write("odds_soccer_uefa_europa_league.json", odds_el)
write("scores_soccer_uefa_europa_league.json", scores_el)
write("fd_competitions_CL_matches.json", {"matches": []})
# 国王杯：1部（レアル・マドリード）× 下部、下部同士（対象外）。11/28 の夜〜翌朝
cdr = [("evCDR0", "2026-11-28T18:00:00Z", "Antequera CF", "Real Madrid", 0.4, 2.2), ("evCDR1", "2026-11-28T18:00:00Z", "SD Ponferradina", "Andorra CF", 1.0, 1.0)]
ev_cdr = [{"id": i, "sport_key": "soccer_spain_copa_del_rey", "commence_time": t, "home_team": h, "away_team": a} for i, t, h, a, _, _ in cdr]
write("events_soccer_spain_copa_del_rey.json", ev_cdr)
write("odds_soccer_spain_copa_del_rey.json", [{**e, "bookmakers": books_for(e["home_team"], e["away_team"], c[4], c[5])} for e, c in zip(ev_cdr, cdr)])
write("espn_esp.copa_del_rey.json", {"events": [{"id": "c1", "date": "2026-11-28T18:00Z", "competitions": [{"status": {"type": {"name": "STATUS_FINAL_AET", "completed": True}},
      "competitors": [{"homeAway": "home", "team": {"displayName": "Antequera"}, "score": "1", "linescores": [{"value": 0}, {"value": 1}, {"value": 0}, {"value": 0}]},
                      {"homeAway": "away", "team": {"displayName": "Real Madrid"}, "score": "2", "linescores": [{"value": 1}, {"value": 0}, {"value": 1}, {"value": 0}]}]}]}]})
# ESPN 形式（カップ戦）: 11/26 にボーンマスとブレントフォードがカラバオ杯
write("espn_eng.league_cup.json", {"events": [{"id": "1", "date": "2026-11-26T19:45Z", "competitions": [{"status": {"type": {"name": "STATUS_FULL_TIME", "completed": True}},
      "competitors": [{"homeAway": "home", "team": {"displayName": "AFC Bournemouth", "shortDisplayName": "Bournemouth"}, "score": "2"},
                      {"homeAway": "away", "team": {"displayName": "Brentford", "shortDisplayName": "Brentford"}, "score": "1"}]}]}]})
_el_events = [{"id": f"r{i}", "date": e["commence_time"].replace(":00Z", "Z"), "competitions": [{"status": {"type": {"name": "STATUS_FULL_TIME", "completed": True}},
      "competitors": [{"homeAway": "home", "team": {"displayName": e["home_team"]}, "score": str(2 - i % 2)},
                      {"homeAway": "away", "team": {"displayName": e["away_team"]}, "score": str(i % 3)}]}]} for i, e in enumerate(ev_el)]
write("espn_uefa.europa.json", {"events": _el_events})
# 5大リーグ以外のクラブの国内日程（ESPN）：ポルトとセルティックは取れる、フェネルバフチェは取れない（休養は不明）


def _espn_team_list(names, base=0):
    return {"sports": [{"leagues": [{"teams": [{"team": {"id": str(base + i), "displayName": n, "shortDisplayName": n, "name": n, "location": n}}
                                               for i, n in enumerate(names)]}]}]}


def _sched(tid, rows):
    """ESPN のチーム日程（全大会）。rows: (日時, slug, 大会名, 相手, ホームか, 自分の得点, 相手の得点, PK戦か)"""
    evs = []
    for when, slug, lname, opp, home, gf, ga, pso in rows:
        me = {"homeAway": "home" if home else "away", "team": {"id": str(tid), "displayName": "me"}, "score": {"value": float(gf), "displayValue": str(gf)}}
        if pso:
            me["score"]["shootoutScore"] = 4.0
        op = {"homeAway": "away" if home else "home", "team": {"id": "999", "displayName": opp}, "score": {"value": float(ga), "displayValue": str(ga)}}
        evs.append({"date": when, "league": {"name": lname, "slug": slug},
                    "competitions": [{"status": {"type": {"completed": True}}, "competitors": [me, op]}]})
    return {"events": evs}


def _espn_ev(i, when, h, a):
    return {"id": i, "date": when, "competitions": [{"status": {"type": {"name": "STATUS_FULL_TIME"}},
            "competitors": [{"homeAway": "home", "team": {"displayName": h}}, {"homeAway": "away", "team": {"displayName": a}}]}]}


write("espn_teams_por.1.json", _espn_team_list(["FC Porto", "Benfica", "Sporting CP"], 500))
# 全大会の結果（ESPN のチーム日程）：ポルトとアーセナル。親善試合は数えない
write("espn_teams_eng.1.json", _espn_team_list(["Arsenal", "Manchester City", "Liverpool", "Chelsea"], 300))
write("espn_sched_500.json", _sched(500, [
    ("2026-11-01T20:00Z", "por.1", "Liga Portugal", "Benfica", True, 2, 2, False),
    ("2026-11-06T20:00Z", "uefa.europa", "UEFA Europa League", "Lyon", False, 1, 0, False),
    ("2026-11-10T20:00Z", "club.friendly", "Club Friendly", "Ajax", True, 5, 0, False),
    ("2026-11-15T20:00Z", "por.taca.portugal", "Taca de Portugal", "Braga", False, 1, 1, True),
    ("2026-11-20T20:00Z", "por.1", "Liga Portugal", "Sporting CP", False, 0, 1, False),
    ("2026-11-24T20:15Z", "por.1", "Liga Portugal", "Benfica", True, 3, 1, False)]))
write("espn_sched_300.json", _sched(300, [
    ("2026-11-08T16:30Z", "eng.1", "Premier League", "Chelsea", True, 2, 0, False),
    ("2026-11-22T15:00Z", "eng.1", "Premier League", "Liverpool", False, 1, 1, False),
    ("2026-11-25T20:00Z", "uefa.champions", "UEFA Champions League", "Bayern Munich", True, 1, 2, False)]))
write("espn_teams_sco.1.json", _espn_team_list(["Celtic", "Rangers"], 600))
write("espn_por.1.json", {"events": [_espn_ev("p1", "2026-11-24T20:15Z", "FC Porto", "Benfica"), _espn_ev("p2", "2026-11-30T18:00Z", "Sporting CP", "FC Porto")]})
write("espn_sco.1.json", {"events": [_espn_ev("s1", "2026-11-25T19:45Z", "Rangers", "Celtic"), _espn_ev("s2", "2026-11-30T15:00Z", "Celtic", "Rangers")]})
write("espn_por.taca.portugal.json", {"events": []})

# プレミア公式ファンタジー（FPL）形式：欠場・出場微妙・出場停止・復帰・長期離脱・移籍（除外）
FPL_NAME = {"Manchester City": "Man City", "Manchester United": "Man Utd", "Nottingham Forest": "Nott'm Forest", "Tottenham Hotspur": "Spurs",
            "Brighton and Hove Albion": "Brighton", "Newcastle United": "Newcastle", "West Ham United": "West Ham", "Leeds United": "Leeds"}
fpl_teams = [{"id": i + 1, "name": FPL_NAME.get(t[2], t[2]), "short_name": t[1][:3].upper()} for i, t in enumerate(PL)]
fpl_events = [{"id": g, "deadline_time": (season_start + timedelta(days=7 * (g - 1)) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "is_current": g == 13, "is_next": g == 14, "finished": g < 13} for g in range(1, 39)]
fpl_events[12]["deadline_time"] = "2026-11-27T18:30:00Z"
fpl_events[13]["deadline_time"] = "2026-11-29T10:00:00Z"
els, pid = [], 0
NOW_MOCK = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)


def _elem(tid, name, status, news, minutes, goals, chance=None, added_days=20):
    global pid
    pid += 1
    pos = 4 if name.endswith(("Ace", "Back")) else 2 if name.endswith("Def") else 3
    els.append({"id": pid, "web_name": name, "element_type": pos, "team": tid, "status": status, "news": news, "minutes": minutes, "goals_scored": goals,
                "chance_of_playing_next_round": chance, "chance_of_playing_this_round": chance,
                "news_added": (NOW_MOCK - timedelta(days=added_days)).strftime("%Y-%m-%dT%H:%M:%S.000000Z") if added_days is not None else None})
    return pid


def _hist(p_id, played):  # played: 12試合分の出場時間（古い順）
    hist = [{"round": i + 1, "kickoff_time": (season_start + timedelta(days=7 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "minutes": mn, "starts": 1 if mn >= 60 else 0} for i, mn in enumerate(played)]
    write(f"fpl_element_{p_id}.json", {"fixtures": [], "history": hist, "history_past": []})


for i, t in enumerate(PL):
    tid = i + 1
    short = t[1].split()[0]
    kind = i % 4
    if kind == 0:  # 最近の離脱（主力・得点源）
        _hist(_elem(tid, short + "Ace", "i", "Hamstring injury - Expected back 20 Dec", 810, 6, 0, 10), [90] * 9 + [0, 0, 0])
    elif kind == 1:  # 出場微妙
        _hist(_elem(tid, short + "Mid", "d", "Knock - 50% chance of playing", 900, 1, 50, 2), [90] * 11 + [75])
    elif kind == 2:  # 出場停止
        _hist(_elem(tid, short + "Def", "s", "Suspended until 1 Dec", 990, 0, 0, 1), [90] * 12)
    else:  # 前節まで欠場 → 復帰
        _hist(_elem(tid, short + "Back", "a", "", 720, 4, None, 3), [90] * 8 + [0, 0, 0, 0])
    _hist(_elem(tid, short + "Long", "i", "Knee injury - Unknown return date", 180, 0, 0, 80), [90, 90] + [0] * 10)
    _hist(_elem(tid, short + "Zero", "i", "Ankle injury - Expected back 01 Jan", 0, 0, 0, 100), [0] * 12)
    _elem(tid, short + "Gone", "u", "Has joined Rangers on loan for the rest of the season", 0, 0, 0, 90)
    _hist(_elem(tid, short + "Fit", "a", "", 1000, 2, None, None), [90] * 12)
write("fpl_bootstrap.json", {"teams": fpl_teams, "events": fpl_events, "elements": els})
print("mock written to", OUT)
