"""チームデータの整理・大勝チェック・逆NG条件・注意タグ・★評価。
★評価のロジックは docs/js/handicap.js の rate() と同じ（サイトで本ハンデを入れたときに同じ計算をする）。
"""
from datetime import datetime, timezone

import jp_handicap as jh

# ---------------------------------------------------------------- football-data の整理


def _iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def build_tables(standings):
    """{team_id: {rank, played, w, d, l, pts, gf, ga, home:{..}, away:{..}, n}}"""
    out = {}
    groups = standings.get("standings", []) if standings else []
    totals = [g for g in groups if g.get("type") == "TOTAL"]
    n_teams = max((len(g.get("table", [])) for g in totals), default=0)
    for g in groups:
        typ = g.get("type")
        for row in g.get("table", []):
            tid = (row.get("team") or {}).get("id")
            if tid is None:
                continue
            rec = {
                "played": row.get("playedGames", 0), "w": row.get("won", 0), "d": row.get("draw", 0),
                "l": row.get("lost", 0), "gf": row.get("goalsFor", 0), "ga": row.get("goalsAgainst", 0),
                "pts": row.get("points", 0), "rank": row.get("position"),
            }
            t = out.setdefault(tid, {"n": n_teams})
            if typ == "TOTAL":
                t.update(rec)
            elif typ == "HOME":
                t["home"] = rec
            elif typ == "AWAY":
                t["away"] = rec
    return out


def _ft(m):
    sc = m.get("score") or {}
    rt = sc.get("regularTime") or {}
    if rt.get("home") is not None:
        return rt["home"], rt["away"]
    ft = sc.get("fullTime") or {}
    if ft.get("home") is not None:
        return ft["home"], ft["away"]
    return None


def venue_tables(matches):
    """終了した試合から会場別（ホーム/アウェイ）の成績を集計（無料枠では順位表に HOME/AWAY が無いため）。"""
    out = {}
    for m in matches:
        if m.get("status") != "FINISHED" or not _ft(m):
            continue
        hg, ag = _ft(m)
        for tid, gf, ga, ven in ((m["homeTeam"]["id"], hg, ag, "home"), (m["awayTeam"]["id"], ag, hg, "away")):
            rec = out.setdefault(tid, {}).setdefault(ven, {"played": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0})
            rec["played"] += 1
            rec["gf"] += gf
            rec["ga"] += ga
            rec["w" if gf > ga else "d" if gf == ga else "l"] += 1
    return out


def team_calendar(fd_by_code, labels):
    """全大会の試合日 {team_id: [(datetime, 大会名), ...]}（休養日数・代表ウィーク判定用）"""
    cal = {}
    for code, matches in fd_by_code.items():
        for m in matches:
            if m.get("status") in ("POSTPONED", "CANCELLED", "SUSPENDED"):
                continue
            d = _iso(m["utcDate"])
            for side in ("homeTeam", "awayTeam"):
                tid = (m.get(side) or {}).get("id")
                if tid is not None:
                    cal.setdefault(tid, []).append((d, labels.get(code, code)))
    for v in cal.values():
        v.sort(key=lambda x: x[0])
    return cal


def add_to_calendar(cal, tid, when, label):
    days = cal.setdefault(tid, [])
    if any(abs((d - when).total_seconds()) < 6 * 3600 for d, _ in days):
        return False
    days.append((when, label))
    days.sort(key=lambda x: x[0])
    return True


def league_form(matches):
    """その大会の直近5試合（古い→新しい）{team_id: ['W','D','L',...]}"""
    fin = sorted((m for m in matches if m.get("status") == "FINISHED" and _ft(m)), key=lambda m: m["utcDate"])
    form = {}
    for m in fin:
        hg, ag = _ft(m)
        h, a = m["homeTeam"]["id"], m["awayTeam"]["id"]
        rh = "W" if hg > ag else "D" if hg == ag else "L"
        ra = {"W": "L", "L": "W", "D": "D"}[rh]
        form.setdefault(h, []).append(rh)
        form.setdefault(a, []).append(ra)
    return {k: v[-5:] for k, v in form.items()}


def _day(d):
    # 欧州の現地日付に近い UTC の日付で数える（日本時間だと深夜キックオフで1日ずれる）
    return d.astimezone(timezone.utc).date()


def rest_days(cal, tid, kickoff):
    """前の試合・次の試合との日数差（現地日付ベース。中N日 = 日数差 - 1）。"""
    days = cal.get(tid) or []
    prev = [x for x in days if x[0] < kickoff and (kickoff - x[0]).total_seconds() > 3 * 3600]
    nxt = [x for x in days if x[0] > kickoff and (x[0] - kickoff).total_seconds() > 3 * 3600]
    r = (_day(kickoff) - _day(prev[-1][0])).days if prev else None
    n = (_day(nxt[0][0]) - _day(kickoff)).days if nxt else None

    def info(x):
        j = x[0].astimezone(timezone.utc)
        return {"date": f"{j.month}/{j.day}", "comp": x[1]}
    return r, n, (info(prev[-1]) if prev else None), (info(nxt[0]) if nxt else None)


# ---------------------------------------------------------------- 大勝チェック・逆NG・注意タグ


def _pg(rec):
    if not rec or not rec.get("played"):
        return None
    return rec["gf"] / rec["played"], rec["ga"] / rec["played"]


def venue_pg(team, venue):
    """venue: 'home'/'away'。会場別が3試合以上ならそれ、なければ全体平均。"""
    if not team:
        return None, None
    v = team.get(venue)
    if v and v.get("played", 0) >= 3:
        gf, ga = _pg(v)
        return (gf, ga), "ホーム" if venue == "home" else "アウェイ"
    t = _pg(team)
    return (t, "全体") if t else (None, None)


def checklist(fav, dog):
    """fav/dog: {'stats':(gf_pg,ga_pg), 'venue':'ホーム', 'form':[...], 'rest':int}"""
    items = []
    fs, ds = fav.get("stats"), dog.get("stats")

    def add(key, label, ok):
        items.append({"key": key, "label": label, "ok": bool(ok)})

    if fs:
        add("fav_attack", f"本命の得点力（{fav['venue']}平均{fs[0]:.2f}点 / 基準2.0以上）", fs[0] >= 2.0)
        add("fav_defense", f"本命の守備安定（{fav['venue']}平均失点{fs[1]:.2f} / 基準0.9以下）", fs[1] <= 0.9)
    if ds:
        add("dog_attack_weak", f"格下の攻撃不足（{dog['venue']}平均{ds[0]:.2f}点 / 基準0.9以下）", ds[0] <= 0.9)
        add("dog_defense_bad", f"格下の守備崩壊（{dog['venue']}平均失点{ds[1]:.2f} / 基準1.8以上）", ds[1] >= 1.8)
    ff = fav.get("form") or []
    if ff:
        w = ff.count("W")
        add("fav_form", f"本命の好調（直近{len(ff)}試合{w}勝 / 基準4勝以上）", w >= 4)
    if fav.get("rest") is not None and dog.get("rest") is not None:
        diff = fav["rest"] - dog["rest"]
        add("rest_gap", f"休養差（本命 中{max(0, fav['rest'] - 1)}日・格下 中{max(0, dog['rest'] - 1)}日 / 基準2日以上多い）", diff >= 2)
    count = sum(1 for i in items if i["ok"])
    ok = {i["key"] for i in items if i["ok"]}
    combo = {"dog_attack_weak", "dog_defense_bad", "fav_form"} <= ok
    if combo:
        count = max(count, 4)
    return {"items": items, "count": count, "combo": combo, "total": len(items)}


def back_ng(fav, dog, fav_is_home, league, p_fav):
    out = []
    ds, fs = dog.get("stats"), fav.get("stats")
    if ds and ds[0] < 1.0:
        out.append(f"格下の得点力不足（{dog['venue']}平均{ds[0]:.2f}点）")
    if fav_is_home and fs and ds and fs[0] >= 1.8 and ds[0] < 1.0:
        out.append("ホームで得点力の高い本命×アウェイで点が取れない格下")
    ff = fav.get("form") or []
    if fav_is_home and fav.get("rank") and fav["rank"] <= 6 and ff and ff[-1] == "L":
        out.append("強豪が直前の敗戦後のホーム戦（反発しやすい）")
    if league in ("CL", "EL") and p_fav >= 0.6:
        out.append("欧州カップの上位本命×格下（格下に欧州での実績がない限り逆は避ける）")
    return out


def dog_strong(dog):
    ds = dog.get("stats")
    if dog.get("rank") and dog.get("n") and dog["rank"] <= dog["n"] / 2:
        return True
    return bool(ds and ds[0] >= 1.4)


# ---------------------------------------------------------------- ★評価（handicap.js と同じ）


def _round(x):
    import math
    return int(math.floor(x + 0.5))


def _stars(conf):
    return 1 if conf < 0.35 else 2 if conf < 0.8 else 3 if conf < 1.3 else 4 if conf < 1.8 else 5


BIG5 = {"PL", "PD", "SA", "BL1", "FL1"}
EURO = {"CL", "EL", "ECL"}
HEAVY = 2    # 本ハンデが公正ラインより2段以上重い（1段 = ラインの1目盛り。0/5→0/6 で1段）
BIG_GAP = 3  # 本ハンデと公正の差が3段以上なら、決める前に公正を取り直す


def back_conditions(k, ctx, is_actual=False):
    """逆（バック）条件。ホームの本命だけが対象（11/17〜12/4の154試合の振り返りから）。
    ①ラインが1〜1.9または2以上（1半〜1半9は単独では数えず、他と重なれば数える）
    ②本命が中2日以内（前の試合で主力を休ませていた本命は、疲労の条件なので数えない）
    ③本命が中3日以内に欧州戦を控える ④国内カップ戦
    （「公正より重い」は逆条件に数えない。rules.md：差は取り直しても残ったときだけ根拠にする）"""
    if not ctx.get("fav_home"):
        return {"target": False, "n": 0, "items": [], "note": ""}
    others, note = [], ""
    fr = ctx.get("fav_rest")
    if fr is not None and fr <= 3:
        if ctx.get("fav_rested"):
            note = f"②本命は中{max(0, fr - 1)}日だが、前の試合で主力を休ませていたので数えない"
        else:
            others.append(f"②本命が中{max(0, fr - 1)}日")
    eg = ctx.get("fav_euro_gap")
    if eg is not None and eg <= 4:
        others.append(f"③本命が中{max(0, eg - 1)}日で{ctx.get('fav_euro_comp') or '欧州戦'}")
    if ctx.get("cup"):
        others.append("④国内カップ戦")
    items = []
    if 20 <= k <= 29 or k >= 40:
        items.append(f"①ライン{jh.label(k)}")
    elif 30 <= k <= 39 and others:
        items.append(f"①ライン{jh.label(k)}（他と重なるので数える）")
    items += others
    return {"target": True, "n": len(items), "items": items, "note": note}


def rate(dist, k, ctx, is_actual=False, payout=1.90):
    """そのハンデで「出し」か「バック」かを決める（条件付きの判定はしない）。
    ホームの本命で逆条件に1個以上当てはまれば逆（バック）をはっきり推奨し、★は件数と逆の期待値で決める。
    逆条件0個のホームの本命で、本ハンデが公正より2段以上重く休養でも有利でなければ見送り（2026-12-12〜）。
    それ以外は出しで、★は出し寄り・バック寄りの材料の差（L）で決める。handicap.js の rate() と同じ計算。"""
    d = jh.metrics(dist, k, "dashi", payout)
    b = jh.metrics(dist, k, "back", payout)
    bc = back_conditions(k, ctx, is_actual)
    info_low = bool(ctx.get("info_low"))
    kf = ctx.get("k_fair", ctx.get("k_est"))
    gap = k - kf if is_actual and kf is not None else None
    warn = [f"本ハンデと公正の差が{abs(gap)}段：決める前に最新オッズ（取引所を含む複数社）で公正を取り直し、欠場・監督のニュースを確認"] \
        if gap is not None and abs(gap) >= BIG_GAP else []
    fr, dr = ctx.get("fav_rest"), ctx.get("dog_rest")
    if bc["n"] >= 1:
        n = bc["n"]
        if n >= 2:
            stars = 4 if b["ev"] > 0 else 3
        else:
            stars = 3 if b["ev"] >= 0.03 else 2
        if info_low:
            stars = min(stars, 3)
        reasons = [f"逆条件に{n}個該当：" + "・".join(bc["items"])] + warn + ([bc["note"]] if bc["note"] else []) + [
                   "振り返り（11/17〜12/4）：逆条件1個以上で逆37勝17敗、2個以上で逆14勝3敗",
                   f"逆の期待値{b['ev'] * 100:+.1f}%（払戻{payout:.2f}）"]
        if info_low:
            reasons.append("データが少ないので★は3まで")
        return {"side": "back", "stars": stars, "lean": -float(n), "bc": bc,
                "dashi_stars": 1, "back_stars": stars, "reasons": reasons, "dashi": _slim(d), "back": _slim(b)}

    rest_adv = fr is not None and dr is not None and fr > dr
    if bc["target"] and gap is not None and gap >= HEAVY and not rest_adv:
        reasons = [f"見送り：逆条件0個のホームの本命だが、本ハンデが公正より{gap}段重く、休養でも格下より有利でない"] + warn + [
                   "振り返り（11/17〜12/11）：ホームの本命・ライン1未満で本ハンデが公正より2段以上重い試合は出し2勝6敗（勝った2試合は本命が休養で有利）"]
        return {"side": "pass", "stars": 0, "lean": 0.0, "bc": bc,
                "dashi_stars": 0, "back_stars": 0, "reasons": reasons, "dashi": _slim(d), "back": _slim(b)}

    pro, con = [], []
    if bc["target"]:
        pro.append("逆条件0個のホームの本命（振り返りで出し24勝16敗）")
        if bc["note"]:
            pro.append(bc["note"])
        if 30 <= k <= 39:
            pro.append("1半台のラインは単独では逆条件にしない（単独だと出しが5試合中4勝）")
    L = 0.3 if bc["target"] else 0.0
    we = max(-1.5, min(1.5, d["win_equiv"] * 12))
    L += we
    if d["win_equiv"] > 0.02:
        pro.append(f"このラインは出し有利（勝ち換算{d['win_equiv']*100:+.1f}%）")
    elif d["win_equiv"] < -0.02:
        con.append(f"このラインは出しに厳しい（勝ち換算{d['win_equiv']*100:+.1f}%）")
    c = ctx.get("c", 0)
    if c >= 4:
        L += 1.25
        pro.append(f"大勝チェック{c}項目に該当")
    elif c == 3:
        L += 0.75
        pro.append("大勝チェック3項目に該当")
    elif c == 2:
        L += 0.25
        pro.append("大勝チェック2項目に該当")
    if d["get"] >= 0.62:
        L += 0.3
        pro.append(f"出しの貰い確率{d['get']*100:.0f}%（一部勝ち含む）")
    if k < 10 and ctx.get("p_fav_win", 0) >= 0.55:
        L += 0.4
        pro.append(f"1点差勝ちで全勝ちのライン（本命勝率{ctx['p_fav_win']*100:.0f}%）")
    if ctx.get("league") in BIG5 and fr is not None and dr is not None and fr >= 4 and fr >= dr:
        L += 0.4
        pro.append(f"リーグ戦で本命が中{fr - 1}日・休養が格下以上（振り返りで出し64%）")
    if ctx.get("intl_after") and ctx.get("league") in BIG5:
        L += 0.3
        pro.append("代表明けで国内戦の本命（振り返りで出し61%）")
    gap_lean = 0.0
    if gap is not None and not ctx.get("fav_home") and gap >= HEAVY and ctx.get("league") in ("CL", "EL"):
        gap_lean = 0.2
        L += gap_lean
        pro.append("欧州カップ戦のアウェイの本命で本ハンデが公正より2段以上重い（振り返りで出し6勝2敗）")
    ng = ctx.get("back_ng", 0)
    if ng:
        L += 0.2 * ng
        pro.append(f"逆NG条件に{ng}つ該当")
    if ctx.get("dog_strong"):
        L -= 0.4
        con.append("格下にも力がある（上位・得点力あり）")
    fw, dw = ctx.get("fav_w"), ctx.get("dog_w")
    if fw is not None and fw <= 1:
        L -= 0.4
        con.append(f"本命が不調（直近5試合{fw}勝）")
    if dw is not None and dw >= 3:
        L -= 0.3
        con.append(f"格下が好調（直近5試合{dw}勝）")
    cap = 5
    if ctx.get("league") == "EL" or ctx.get("cup"):
        L -= 0.3
        cap = 4
        con.append("ELやカップ戦は本命が崩れやすい")
    if ctx.get("fav_concern"):
        L -= 1.0
        con.append("本命に確定的な不安材料（AI調査）")
    L += max(-1, min(1, ctx.get("ai_adj", 0)))
    if info_low:
        cap = min(cap, 3)
    stars = max(1, min(cap, _stars(L) if L > 0 else 1))
    reasons = warn + pro + con
    if gap_lean:
        # 公正との差を根拠にした★は2まで（差だけで★3以上にしない）
        s_wo = max(1, min(cap, _stars(L - gap_lean) if L - gap_lean > 0 else 1))
        if stars > s_wo and stars > 2:
            stars = max(s_wo, 2)
            reasons.append("公正との差を根拠にした★は2まで")
    if not bc["target"]:
        reasons.insert(0, "逆条件の対象外（アウェイの本命）")
    if info_low:
        reasons.append("データが少ないので★は3まで")
    return {"side": "dashi", "stars": stars, "lean": round(L, 3), "bc": bc,
            "dashi_stars": stars, "back_stars": 0, "reasons": reasons, "dashi": _slim(d), "back": _slim(b)}


def _slim(m):
    return {k: (round(v, 4) if isinstance(v, float) else {kk: round(vv, 4) for kk, vv in v.items()})
            for k, v in m.items()}
