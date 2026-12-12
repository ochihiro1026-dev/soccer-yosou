"""毎日6時・18時（JST）に GitHub Actions から実行されるメイン処理。

1. The Odds API で今日の夜〜翌朝の試合と1X2・オーバー/アンダーのオッズを取得
2. football-data.org で順位・ホーム/アウェイ戦績・直近5試合・日程（休養日数）・主審・結果を取得
3. 市場オッズから得点分布を作り、日本式の推定ハンデ・予想スコア・★評価を計算
4. （任意）AI が Web 検索で欠場・ターンオーバー・主審の傾向などを調べて追記
5. 前日までの予想の結果を確認して振り返りデータを更新
6. docs/data/*.json に書き出し → GitHub Pages のサイトが読み込む
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ai_notes  # noqa: E402
import injuries  # noqa: E402
import analysis as an  # noqa: E402
import history as hs  # noqa: E402
import jp_handicap as jh  # noqa: E402
import model as md  # noqa: E402
import sources as src  # noqa: E402
import teams_ja  # noqa: E402
from config import (AI_MAX_MATCHES, AI_RUN_HOURS, ARCHIVE_DAYS, BACK_HEAVY, CUP_LEAGUES, CUPS, JST, LEAGUES, ODDS_MARKETS,  # noqa: E402
                    ODDS_MARKETS_MORNING, ODDS_REGIONS, OTHER_CUPS, OTHER_LEAGUES, PAYOUT_RATE, STRICT_BUMP)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
WEEK = "月火水木金土日"


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def now_jst():
    fixed = os.environ.get("NOW_JST", "").strip()  # テスト用
    if fixed:
        return datetime.fromisoformat(fixed).replace(tzinfo=JST)
    return datetime.now(JST)


def slate_window(now):
    d = now.date() if now.hour >= 5 else (now - timedelta(days=1)).date()
    start = datetime(d.year, d.month, d.day, 12, 0, tzinfo=JST)
    return d, start, start + timedelta(hours=24)


def fmt_jst(dt):
    j = dt.astimezone(JST)
    return f"{j.month}/{j.day}({WEEK[j.weekday()]}) {j:%H:%M}"


def utc_str(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- オッズの整理

def parse_books(ev):
    home, away = ev["home_team"], ev["away_team"]
    books, totals, updated = [], [], []
    for bm in ev.get("bookmakers", []):
        for mk in bm.get("markets", []):
            oc = mk.get("outcomes", [])
            if mk.get("key") == "h2h":
                p = {o["name"]: o["price"] for o in oc}
                if home in p and away in p and "Draw" in p:
                    books.append({"key": bm["key"], "title": bm.get("title", bm["key"]),
                                  "h": p[home], "d": p["Draw"], "a": p[away]})
                    if mk.get("last_update"):
                        updated.append(mk["last_update"])
            elif mk.get("key") == "totals":
                ov = next((o for o in oc if o["name"] == "Over"), None)
                un = next((o for o in oc if o["name"] == "Under"), None)
                if ov and un and ov.get("point") == un.get("point") and ov.get("point") is not None:
                    totals.append({"key": bm["key"], "point": float(ov["point"]), "over": ov["price"], "under": un["price"]})
    return books, totals, (max(updated) if updated else None)


def pair_fd(ev, fd_list):
    ko = iso(ev["commence_time"])
    best, best_s = None, 0.0
    for m in fd_list:
        if abs((iso(m["utcDate"]) - ko).total_seconds()) > 3 * 3600:
            continue
        ht, at = m.get("homeTeam") or {}, m.get("awayTeam") or {}
        sh = max(teams_ja.similarity(ev["home_team"], ht.get("name") or ""),
                 teams_ja.similarity(ev["home_team"], ht.get("shortName") or ""))
        sa = max(teams_ja.similarity(ev["away_team"], at.get("name") or ""),
                 teams_ja.similarity(ev["away_team"], at.get("shortName") or ""))
        if sh + sa > best_s:
            best, best_s = m, sh + sa
    return best if best_s >= 1.3 else None


# ---------------------------------------------------------------- 1試合の分析

# 代表戦の期間（毎年だいたいこの時期。冬の中断やCLの間隔を「代表ウィーク」と取り違えないため）
INTL_WINDOWS = [((3, 18), (4, 2)), ((5, 30), (6, 14)), ((8, 30), (9, 13)), ((9, 20), (10, 16)), ((11, 7), (11, 21))]


def intl_window(d1, d2):
    """d1〜d2 の間が代表戦の期間に重なるか。"""
    for y in {d1.year, d2.year}:
        for (m1, a1), (m2, a2) in INTL_WINDOWS:
            w1, w2 = d1.replace(year=y, month=m1, day=a1), d1.replace(year=y, month=m2, day=a2)
            if d1 <= w2 and w1 <= d2:
                return True
    return False


def team_block(name_en, fd_team, tables, forms, cal, kickoff, venue, cl_ids):
    fd_team = fd_team or {}
    ja, aliases = teams_ja.display(name_en, fd_team.get("shortName") or "", fd_team.get("name") or "")
    tid = fd_team.get("id")
    tab = tables.get(tid) if tid is not None else None
    stats, vlabel = an.venue_pg(tab, venue)
    # 今季の全大会の結果（ESPN のチーム日程）：直近5試合を全大会で出し、休養の計算にも足す（取れない大会の試合を拾う）
    rows = RESULTS.get(name_en) if tid not in UNCOVERED else None
    form_list = None
    if rows:
        past = [r for r in rows if (kickoff - r["when"]).total_seconds() > 3 * 3600]
        if tid is not None:
            for r in past[-12:]:
                an.add_to_calendar(cal, tid, r["when"], r["label"])
        form_list = []
        for r in past[-5:]:
            j = r["when"].astimezone(timezone.utc)
            form_list.append({"r": _wdl(r), "d": f"{j.month}/{j.day}",
                              "c": r["label"], "s": f"{r['gf']}-{r['ga']}" + ("（PK）" if r.get("pso") else ""),
                              "o": teams_ja.display(r["opp"])[0] if r.get("opp") else "", "h": r["home"]})
    form_lg, form_eu = split_form(rows if rows else [], kickoff, tid)
    rest, nxt, prev_info, next_info = an.rest_days(cal, tid, kickoff) if tid is not None else (None, None, None, None)
    rest_note = None
    if tid in UNCOVERED:  # 国内リーグの日程が取れない国のクラブ：欧州戦どうしの間隔は実際の休養ではないので出さない
        rest, nxt, prev_info, next_info = None, None, None, None
        rest_note = "国内リーグの日程が取れないため不明"
    vrec = (tab or {}).get(venue)
    return {
        "name_ja": ja, "name_en": name_en, "aliases": aliases, "fd_id": tid, "fd_name": fd_team.get("name"),
        "rank": (tab or {}).get("rank"), "n": (tab or {}).get("n"), "pts": (tab or {}).get("pts"),
        "played": (tab or {}).get("played"), "w": (tab or {}).get("w"), "d": (tab or {}).get("d"),
        "l": (tab or {}).get("l"), "gf": (tab or {}).get("gf"), "ga": (tab or {}).get("ga"),
        "venue_rec": vrec, "venue": vlabel, "stats": [round(stats[0], 2), round(stats[1], 2)] if stats else None,
        "form": [x["r"] for x in form_list] if form_list else (forms.get(tid, []) if tid is not None else []),
        "form_comp": forms.get(tid, []) if tid is not None else [], "form_list": form_list or None,
        "form_lg": form_lg, "form_eu": form_eu, "rest": rest, "next_gap": nxt,
        "prev_match": prev_info, "next_match": next_info,
        "in_cl": tid in cl_ids if tid is not None else False, "rest_note": rest_note,
    }


def analyze(ev, lg, fd_match, ctx_data, slate):
    sport, code, league_ja, _fd_code = lg
    books, totals, updated = parse_books(ev)
    if not books:
        return None
    (ph, pdraw, pa), basis = md.consensus_1x2(books)
    tot = md.consensus_totals(totals)
    lh, la = md.fit_lambdas(ph, pa, tot)
    mat = md.score_matrix(lh, la)
    fav = "h" if ph >= pa else "a"
    dist = md.margin_dist(mat, fav)
    k_fair = jh.fair_line(dist)
    k_est = min(jh.MAX_K, k_fair + STRICT_BUMP)

    kickoff = iso(ev["commence_time"])
    tables, forms, cal, cl_ids = ctx_data
    fdh = (fd_match or {}).get("homeTeam")
    fda = (fd_match or {}).get("awayTeam")
    home = team_block(ev["home_team"], fdh, tables, forms, cal, kickoff, "home", cl_ids)
    away = team_block(ev["away_team"], fda, tables, forms, cal, kickoff, "away", cl_ids)
    ft, dt = (home, away) if fav == "h" else (away, home)
    p_fav = ph if fav == "h" else pa

    chk = an.checklist(ft, dt)
    bng = an.back_ng(ft, dt, fav == "h", code, p_fav)
    info_low = not (ft.get("stats") and dt.get("stats"))

    flags = []
    if code == "EL":
        flags.append("EL：CLより本命が崩れやすい")
    if code == "CL":
        flags.append("CL：本命がハンデをクリアしやすい傾向")
    is_cup = code in {c[1] for c in CUP_LEAGUES}
    if is_cup:
        flags.append("カップ戦：主力の温存（ターンオーバー）に注意。スタメン発表後のオッズを確認")
        for t in (home, away):
            if not t.get("rank"):
                flags.append(f"{t['name_ja']}は1部以外（リーグのデータなし）")
    rests = [t["rest"] for t in (home, away) if t.get("rest") is not None]
    ko_day = kickoff.astimezone(JST).date()
    intl_after = len(rests) == 2 and min(rests) >= 11 and intl_window(ko_day - timedelta(days=min(rests)), ko_day)
    if intl_after:
        flags.append("代表ウィーク明け：強豪がハンデを千切るかのブレが大きい")
    if ft.get("next_gap") and ft["next_gap"] >= 11 and ft.get("in_cl") and intl_window(ko_day, ko_day + timedelta(days=ft["next_gap"])):
        flags.append("代表ウィーク前：CL組の強豪は勝ってもハンデをちぎりきらない傾向")
    for t in (home, away):
        if t.get("rest") is not None and t["rest"] <= 4:
            flags.append(f"{t['name_ja']}は中{t['rest'] - 1}日の連戦（市場は織り込み済み。疲労だけで割り引かない）")
    fav_prices = [b["h"] if fav == "h" else b["a"] for b in books]
    if len(fav_prices) >= 3 and (max(fav_prices) - min(fav_prices)) / min(fav_prices) >= 0.08:
        flags.append(f"業者間で本命オッズの差が大きい（{min(fav_prices):.2f}〜{max(fav_prices):.2f}）")
    if info_low:
        flags.append("データが少ない試合（確信度を下げる）")
    if 0.45 <= p_fav <= 0.55 and k_est >= 10:
        flags.append("勝率5割前後で0半以上：引分けで全負けに注意")

    ctx = {"c": chk["count"], "p_fav_win": round(p_fav, 4), "info_low": info_low, "league": code,
           "intl_after": intl_after, "fav_concern": False, "dog_strong": an.dog_strong(dt),
           "back_ng": len(bng), "ai_adj": 0, "k_est": k_est, "cup": is_cup,
           "fav_w": ft["form"].count("W") if ft.get("form") else None,
           "dog_w": dt["form"].count("W") if dt.get("form") else None,
           # 逆条件・出し寄り条件の判定用
           "fav_home": fav == "h", "fav_rest": ft.get("rest"), "dog_rest": dt.get("rest"), "k_fair": k_fair, "fav_rested": None,
           "fav_euro_gap": ft.get("next_gap") if (ft.get("next_match") or {}).get("comp") in an.EURO else None,
           "fav_euro_comp": (ft.get("next_match") or {}).get("comp") if (ft.get("next_match") or {}).get("comp") in an.EURO else None}
    rating = an.rate(dist, k_est, ctx, is_actual=False, payout=PAYOUT_RATE)

    pin = next((b for b in books if b["key"] == "pinnacle"), None)
    avg = {k: round(sum(b[k] for b in books) / len(books), 2) for k in ("h", "d", "a")}
    best = {k: max(b[k] for b in books) for k in ("h", "d", "a")}
    refs = [r.get("name") for r in (fd_match or {}).get("referees", []) if r.get("type") in (None, "REFEREE")]

    return {
        "id": ev["id"], "fd_id": (fd_match or {}).get("id"), "sport": sport, "league": code, "league_ja": league_ja,
        "slate": slate, "kickoff": kickoff.astimezone(JST).isoformat(), "kickoff_jst": fmt_jst(kickoff),
        "home": home, "away": away, "fav": fav, "referee": refs[0] if refs else None,
        "odds": {"pinnacle": {k: pin[k] for k in ("h", "d", "a")} if pin else None, "avg": avg, "best": best,
                 "books": len(books), "book_names": [b["title"] for b in books][:30], "basis": basis,
                 "totals": {"point": tot[0], "over_prob": round(tot[1], 3)} if tot else None,
                 "updated": iso(updated).astimezone(JST).strftime("%m/%d %H:%M") if updated else None},
        "prob": {"h": round(ph, 4), "d": round(pdraw, 4), "a": round(pa, 4)},
        "lambda": {"h": lh, "a": la}, "xg_total": round(lh + la, 2),
        "margin": [round(p, 5) for p in dist],
        "scores": md.predicted_scores(mat, (ph, pdraw, pa)), "extras": md.extras(mat),
        "line": {"fair": k_fair, "fair_label": jh.label(k_fair), "est": k_est, "est_label": jh.label(k_est)},
        "checklist": chk, "back_ng": bng, "flags": flags, "ctx": ctx, "rating": rating, "ai": None,
    }


# ---------------------------------------------------------------- メイン

def morning_lines(prev):
    """前回の latest.json から、朝の更新時点の推定ハンデを試合IDごとに取り出す。"""
    out = {}
    from_morning = (prev.get("generated_at") or "")[11:13] < "12"
    for pm in prev.get("matches", []):
        line = pm.get("line") or {}
        if line.get("morning"):
            out[pm["id"]] = line["morning"]  # 18時の再実行でも朝の値を保つ
        elif from_morning and line.get("est") is not None:
            fav = pm.get("fav")
            out[pm["id"]] = {"k": line["est"], "label": line.get("est_label"), "fav": fav,
                             "fav_ja": ((pm.get("home") if fav == "h" else pm.get("away")) or {}).get("name_ja")}
    return out


def attach_morning(matches, slate, latest_path):
    try:
        prev = json.load(open(latest_path, encoding="utf-8"))
    except (OSError, ValueError):
        return
    if prev.get("slate") != slate:
        return
    mo = morning_lines(prev)
    for m in matches:
        if m["id"] in mo:
            m["line"]["morning"] = mo[m["id"]]


def main():
    odds_key = os.environ.get("ODDS_API_KEY", "").strip()
    fd_key = os.environ.get("FOOTBALL_DATA_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    af_key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    site_url = os.environ.get("SITE_URL", "").strip()
    if not odds_key and not src.MOCK_DIR:
        raise SystemExit("ODDS_API_KEY が未設定です（Settings → Secrets and variables → Actions）")

    now = now_jst()
    slate, start, end = slate_window(now)
    slot = "朝6時" if now.hour < 12 else "夜18時"
    print(f"[INFO] {now:%Y-%m-%d %H:%M} JST / 対象 {fmt_jst(start)}〜{fmt_jst(end)}")

    # 1) 試合の有無（無料エンドポイント）→ 試合があるリーグだけオッズを取る
    t_from, t_to = utc_str(max(now, start)), utc_str(end)
    active, league_events = [], {}
    for lg in LEAGUES:
        evs = src.odds_events(odds_key, lg[0], t_from, t_to)
        if evs:
            active.append(lg)
            league_events[lg[0]] = evs
    cup_events = {}
    for cup in CUP_LEAGUES:
        evs = src.odds_events(odds_key, cup[0], t_from, t_to)
        if evs:
            cup_events[cup[0]] = evs
    print(f"[INFO] 試合のある大会: {[lg[1] for lg in active]} / カップ戦: {[c[1] for c in CUP_LEAGUES if c[0] in cup_events]}")

    # 2) football-data（全大会の日程を取って休養日数を出す）
    fd_matches, fd_tables, fd_forms, active_cups, top_key2team = {}, {}, {}, [], {}
    if fd_key or src.MOCK_DIR:
        for lg in LEAGUES:
            code = lg[3]
            if not code:
                continue
            fd_matches[code] = (src.fd_matches(fd_key, code) or {}).get("matches", [])
            fd_forms[code] = an.league_form(fd_matches[code])
            FD_FORMS[code] = fd_forms[code]
        top_key2team = {}
        for code, ms in fd_matches.items():
            if code == "CL":
                continue
            for m in ms:
                for side in ("homeTeam", "awayTeam"):
                    t = m.get(side) or {}
                    for k in team_keys(t.get("name"), t.get("shortName")):
                        top_key2team.setdefault(code, {}).setdefault(k, t)
        for cup in CUP_LEAGUES:
            evs = cup_events.get(cup[0]) or []
            top = top_key2team.get(cup[3], {})
            keep = [ev for ev in evs if cup_team(ev["home_team"], top) or cup_team(ev["away_team"], top)]
            if keep:
                active_cups.append(cup)
        need_tables = {lg[3] for lg in active if lg[3]} | {c[3] for c in active_cups}
        for code in sorted(need_tables):
            if code:
                tab = an.build_tables(src.fd_standings(fd_key, code))
                for tid, v in an.venue_tables(fd_matches.get(code, [])).items():
                    t = tab.setdefault(tid, {})
                    for ven in ("home", "away"):
                        if ven not in t and ven in v:
                            t[ven] = v[ven]
                fd_tables[code] = tab
    all_fd = [m for ms in fd_matches.values() for m in ms]
    cal = an.team_calendar(fd_matches, {lg[3]: lg[2] for lg in LEAGUES if lg[3]})
    # CL・EL のクラブ：football-data のチームに結びつけ、無ければ仮のID（EL は football-data に無い）。
    # 5大リーグ以外のクラブは、その国の国内リーグ・国内カップの日程を ESPN から足す
    euro_team, others = build_euro_teams(all_fd, top_key2team, league_events, fd_matches)
    add_cup_dates(cal, all_fd, now, {k: tid for tid, (nm, t) in others.items() for k in team_keys(nm, t.get("name"))})
    UNCOVERED.clear()
    UNCOVERED.update(add_other_domestic(cal, others, now))
    # 今日の試合のクラブの今季の全大会の結果（直近5試合・休養用）
    big5_slugs = [ESPN_SLUG[lg[0]] for lg in LEAGUES if lg[1] in ("PL", "PD", "SA", "BL1", "FL1")]
    code2slug = {lg[3]: ESPN_SLUG[lg[0]] for lg in LEAGUES if lg[1] in ("PL", "PD", "SA", "BL1", "FL1")}
    want = {}
    for lg in active:
        scope = big5_slugs + [x[0] for x in OTHER_LEAGUES] if lg[1] in ("CL", "EL") else [ESPN_SLUG.get(lg[0])]
        for ev in league_events.get(lg[0], []) or []:
            if start <= iso(ev["commence_time"]) < end:
                for nm in (ev.get("home_team"), ev.get("away_team")):
                    want.setdefault(nm, [s_ for s_ in scope if s_])
    for cup in active_cups:
        for ev in cup_events.get(cup[0], []) or []:
            if start <= iso(ev["commence_time"]) < end:
                for nm in (ev.get("home_team"), ev.get("away_team")):
                    if code2slug.get(cup[3]):
                        want.setdefault(nm, [code2slug[cup[3]]])
    try:
        build_results(want, now)
    except Exception as e:  # noqa: BLE001  取れなくても予想は出す（その大会だけの直近5試合になる）
        print(f"[WARN] 全大会の結果: {e}")
    cl_ids = {t for m in fd_matches.get("CL", []) for t in ((m.get("homeTeam") or {}).get("id"), (m.get("awayTeam") or {}).get("id")) if t}

    # 3) オッズ → 分析
    matches = []
    markets = ODDS_MARKETS if now.hour >= 12 else ODDS_MARKETS_MORNING
    print(f"[INFO] オッズの市場: {markets}")
    for lg in active:
        evs = src.odds_odds(odds_key, lg[0], t_from, t_to, ODDS_REGIONS, markets)
        code = lg[3]
        ctx_data = (fd_tables.get(code, {}), fd_forms.get(code, {}), cal, cl_ids)
        for ev in evs:
            ko = iso(ev["commence_time"])
            if not (start <= ko < end) or ko <= now:
                continue
            fdm = pair_fd(ev, fd_matches.get(code, [])) if code else None
            if lg[1] in ("CL", "EL"):
                fdm = dict(fdm or {})
                fdm["homeTeam"] = (fdm.get("homeTeam") if fdm.get("homeTeam") else None) or euro_team(ev["home_team"])
                fdm["awayTeam"] = (fdm.get("awayTeam") if fdm.get("awayTeam") else None) or euro_team(ev["away_team"])
            m = analyze(ev, lg, fdm, ctx_data, slate.isoformat())
            if m:
                matches.append(m)
    for cup in active_cups:
        sport, code, ja, top_code = cup
        top = top_key2team.get(top_code, {})
        evs = src.odds_odds(odds_key, sport, t_from, t_to, ODDS_REGIONS, markets)
        ctx_data = (fd_tables.get(top_code, {}), fd_forms.get(top_code, {}), cal, cl_ids)
        for ev in evs:
            ko = iso(ev["commence_time"])
            if not (start <= ko < end) or ko <= now:
                continue
            ht, at = cup_team(ev["home_team"], top), cup_team(ev["away_team"], top)
            if not (ht or at):
                continue  # 1部のチームが出ない試合は対象外
            m = analyze(ev, (sport, code, ja, None), {"homeTeam": ht, "awayTeam": at}, ctx_data, slate.isoformat())
            if m:
                matches.append(m)
    matches.sort(key=lambda m: (m["kickoff"], m["league"]))
    print(f"[INFO] 分析した試合: {len(matches)}")

    # 3.5) 欠場・出場停止・出場微妙・復帰見込み（プレミアは公式ファンタジーの無料データ。他は API-Football の今季対応プランがあれば）
    if matches:
        scorers = {}
        if af_key and (fd_key or src.MOCK_DIR):
            codes = sorted({lg[3] for lg in active if lg[3]} | {c[3] for c in active_cups})
            for code in codes:
                for s_ in (src.fd_scorers(fd_key, code) or {}).get("scorers", []):
                    tid, g = (s_.get("team") or {}).get("id"), s_.get("goals") or 0
                    if tid is not None and g >= 2:
                        scorers.setdefault(tid, {})[(s_.get("player") or {}).get("name", "")] = g
        try:
            injuries.build(matches, now, af_key, os.path.join(DATA, "fpl_state.json"), scorers)
        except Exception as e:  # noqa: BLE001  欠場情報が取れなくても予想は出す
            injuries.status["state"] = f"エラー：{str(e)[:80]}"
            print(f"[WARN] 欠場情報: {e}")
        print(f"[INFO] 欠場情報: {injuries.status['state']} / 呼び出し {injuries.status['calls']}回")

    # 4) AI（任意）
    ai_status = "未使用（AIキー未設定）"
    hours = {h.strip() for h in AI_RUN_HOURS.split(",")}
    run_hour = "6" if now.hour < 12 else "18"
    if (anthropic_key or gemini_key) and matches and run_hour in hours:
        try:
            notes, ai_status = ai_notes.run(matches, anthropic_key, gemini_key, AI_MAX_MATCHES)
        except Exception as e:  # noqa: BLE001  AI が失敗しても予想は出す
            notes, ai_status = {}, f"エラー：{str(e)[:80]}"
        n_abs = 0
        for m in matches:
            note = notes.get(m["id"])
            if not note:
                continue
            # 表示だけに使う（オッズは発表済みの欠場を織り込んでいるので★は変えない）
            m["ai"] = {k: note.get(k) for k in ("absences", "rotation", "referee", "motivation", "other", "previews", "summary", "sources", "model")}
            if not m.get("absences") and (note["home_abs"] or note["away_abs"]):
                m["absences"] = {"src": "AI", "keyed": True, "home": note["home_abs"], "away": note["away_abs"]}
                n_abs += 1
        ai_status = f"{ai_status}（{len(notes)}試合・うち欠場一覧{n_abs}試合）"
        print(f"[INFO] AI: {ai_status}")
    elif (anthropic_key or gemini_key):
        ai_status = f"この時間は実行しない設定（AI_RUN_HOURS={AI_RUN_HOURS}）"

    # 5) 振り返り
    os.makedirs(os.path.join(DATA, "archive"), exist_ok=True)
    hist_path = os.path.join(DATA, "history.json")
    hist = hs.load(hist_path)
    settle_history(hist, now, all_fd, odds_key)
    # 前の試合での主力の出場時間（プレミアのクラブは FPL）→ 主力を休ませていた本命は中2日の逆条件を数えない
    for m in matches:
        pmn = m.get("prev_minutes")
        if pmn and pmn.get("fav_rested") is not None and m["ctx"].get("fav_rested") != pmn["fav_rested"]:
            m["ctx"]["fav_rested"] = pmn["fav_rested"]
            m["rating"] = an.rate(m["margin"], m["line"]["est"], m["ctx"], is_actual=False, payout=PAYOUT_RATE)
    hs.upsert(hist, matches, now)
    hs.save(hist_path, hist, now)

    for m in matches:
        try:
            m["tz"] = match_tz(m, top_key2team)
            m["kickoff_local"] = local_label(m["kickoff"], m["tz"])
        except Exception as e:  # noqa: BLE001
            print(f"[WARN] 現地時間: {e}")
    # 6) 書き出し（18時の更新では、朝6時の推定ハンデを添える）
    if now.hour >= 12:
        attach_morning(matches, slate.isoformat(), os.path.join(DATA, "latest.json"))
    payload = {
        "generated_at": now.isoformat(timespec="minutes"), "generated_jst": f"{fmt_jst(now)}（{slot}の更新）",
        "slate": slate.isoformat(), "slate_label": f"{slate.month}/{slate.day}({WEEK[slate.weekday()]}) 夜〜翌朝",
        "window": [start.isoformat(), end.isoformat()],
        "settings": {"strict_bump": STRICT_BUMP, "payout": PAYOUT_RATE, "back_heavy": BACK_HEAVY},
        "status": {"odds": src.status["odds"], "football_data": src.status["football_data"],
                   "odds_remaining": src.status["odds_remaining"], "ai": ai_status, "espn": src.status["espn"],
                   "espn_detail": src.status.get("espn_detail"), "espn_other": src.status.get("espn_other"), "espn_form": src.status.get("espn_form"),
                   "injuries": injuries.status["state"], "af_remaining": injuries.status["remaining"],
                   "warnings": src.status["warnings"][:10]},
        "matches": matches,
    }
    with open(os.path.join(DATA, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(DATA, "archive", f"{slate.isoformat()}.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    prune_archive(now)
    print(f"[INFO] 書き出し完了: {len(matches)}試合 / オッズ残り {src.status['odds_remaining']}")
    notify(webhook, payload, site_url)


UNCOVERED = set()  # 国内の日程が取れないクラブ（休養は「不明」にする）
RESULTS = {}  # Odds API のチーム名 -> 今季の全大会の結果（ESPN のチーム日程。親善試合は除く）
FD_FORMS = {}  # football-data の大会コード -> {team_id: 直近5試合}（ESPN が取れないときの予備）
BIG5_CODES = ("PL", "PD", "SA", "BL1", "FL1")


def _wdl(r):
    return "W" if r["gf"] > r["ga"] else "L" if r["gf"] < r["ga"] else "D"


def _euro_name(slug):
    s = slug or ""
    return "ECL" if s.startswith("uefa.europa.conf") else "EL" if s.startswith("uefa.europa") else "CL" if s.startswith("uefa.champions") else "欧州"


def split_form(rows, kickoff, tid):
    """リーグ戦と欧州カップ戦それぞれの直近5試合 ({"c": 大会名, "f": ['W', ...]}, 同じ)。無ければ None。"""
    lg_slugs = {ESPN_SLUG[lg[0]] for lg in LEAGUES if lg[1] in BIG5_CODES} | {x[0] for x in OTHER_LEAGUES}
    past = [r for r in rows if (kickoff - r["when"]).total_seconds() > 3 * 3600]
    lr = [r for r in past if r["slug"] in lg_slugs][-5:]
    er = [r for r in past if (r["slug"] or "").startswith("uefa.") and "super" not in r["slug"]][-5:]
    form_lg = {"c": lr[-1]["label"], "f": [_wdl(r) for r in lr]} if lr else None
    names = {_euro_name(r["slug"]) for r in er}
    form_eu = {"c": names.pop() if len(names) == 1 else "欧州", "f": [_wdl(r) for r in er]} if er else None
    # ESPN が取れないクラブは football-data（5大リーグ・CL）で補う
    if tid is not None and form_lg is None:
        for lg in LEAGUES:
            if lg[1] in BIG5_CODES and FD_FORMS.get(lg[3], {}).get(tid):
                form_lg = {"c": lg[2], "f": FD_FORMS[lg[3]][tid]}
                break
    if tid is not None and form_eu is None and FD_FORMS.get("CL", {}).get(tid):
        form_eu = {"c": "CL", "f": FD_FORMS["CL"][tid]}
    return form_lg, form_eu


def slug_labels():
    lab = {"uefa.super_cup": "UEFAスーパー杯", "fifa.cwc": "クラブW杯", "uefa.champions_qual": "CL予選",
           "uefa.europa_qual": "EL予選", "uefa.europa.conf_qual": "ECL予選", "fra.super_cup": "フランス・スーパー杯",
           "ger.super_cup": "ドイツ・スーパー杯", "eng.charity": "コミュニティ・シールド"}
    for lg in LEAGUES + CUP_LEAGUES:
        if ESPN_SLUG.get(lg[0]):
            lab[ESPN_SLUG[lg[0]]] = lg[2]
    for s_, l_ in CUPS:
        lab[s_] = l_
    for s_, l_, _c in OTHER_LEAGUES + OTHER_CUPS:
        lab[s_] = l_
    return lab


CAL_YEAR_SLUGS = {"nor.1", "swe.1", "irl.1", "nir.1"}  # 春秋制（1月〜12月が1シーズン）のリーグ


def build_results(want, now):
    """want: {Odds API のチーム名: [探すリーグの ESPN slug, ...]}。ESPN のチーム日程から今季の全大会の結果を RESULTS に入れる。"""
    RESULTS.clear()
    if not want:
        return
    from concurrent.futures import ThreadPoolExecutor
    slugs = sorted({s_ for v in want.values() for s_ in v})
    with ThreadPoolExecutor(max_workers=8) as ex:
        idx = dict(zip(slugs, ex.map(src.espn_team_index, slugs)))
    seasons = {}
    ids = {}
    for nm, scope in want.items():
        best, best_s = None, 0.0
        for s_ in scope:
            for eid, names in idx.get(s_) or []:
                sc = max((teams_ja.similarity(nm, x) for x in names), default=0.0)
                sc += 0.01 * any(teams_ja.norm(x) == teams_ja.norm(nm) for x in names)
                if sc > best_s:
                    best, best_s = (eid, s_), sc
        if best and best_s >= 0.85:
            ids[nm] = best[0]
            # ESPN の season：秋春制は開幕の年。春秋制のリーグは年明け〜開幕前に前の年のシーズンも見る
            y = now.year if now.month >= 7 else now.year - 1
            seasons[best[0]] = (y,) if best[1] not in CAL_YEAR_SLUGS or now.month >= 7 else (now.year - 1, now.year)
    uniq = sorted(set(ids.values()))
    with ThreadPoolExecutor(max_workers=8) as ex:
        got = dict(zip(uniq, ex.map(lambda e: src.espn_team_results(e, seasons[e]), uniq)))
    labels = slug_labels()
    for nm, eid in ids.items():
        rows = got.get(eid)
        if rows is None:
            continue
        out = []
        for r in rows:
            try:
                out.append({**r, "when": iso(r["when"]), "label": labels.get(r["slug"], r["league"])})
            except Exception:  # noqa: BLE001
                continue
        out.sort(key=lambda r: r["when"])
        RESULTS[nm] = out
    src.status["espn_form"] = f"{len(RESULTS)}/{len(want)}クラブの全大会の結果"
    miss = [nm for nm in want if nm not in RESULTS]
    print(f"[INFO] 全大会の結果: {src.status['espn_form']} 取れず: {miss[:12]}")


def build_euro_teams(all_fd, top_key2team, league_events, fd_matches=None):
    """CL・EL のクラブを football-data のチームに結びつける関数と、5大リーグ以外のクラブ {id: (名前, チーム)} を返す。"""
    key2team = {}
    for mm in all_fd:
        for side in ("homeTeam", "awayTeam"):
            t = mm.get(side) or {}
            if t.get("id") is not None:
                for k in team_keys(t.get("name"), t.get("shortName")):
                    key2team.setdefault(k, t)
    big5 = {k for code, top in top_key2team.items() if code in ("PL", "PD", "SA", "BL1", "FL1") for k in top}
    syn = {}

    def euro_team(name):
        keys = team_keys(name)
        t = next((key2team[k] for k in keys if k in key2team), None)
        if t is None:
            sid = "x:" + teams_ja.norm(name)
            t = syn.setdefault(sid, {"id": sid, "name": name, "shortName": name})
        return t

    others = {}
    for lg in LEAGUES:
        if lg[1] not in ("CL", "EL"):
            continue
        for ev in league_events.get(lg[0], []) or []:
            # 試合の日時でも football-data の試合と組み合わせる（「AEK Athens」と「PAE AEK」のように名前が違うクラブのため）
            pm = pair_fd(ev, (fd_matches or {}).get(lg[3]) or []) if lg[3] and ev.get("commence_time") else None
            for nm, side in ((ev.get("home_team"), "homeTeam"), (ev.get("away_team"), "awayTeam")):
                if not nm:
                    continue
                t = (pm or {}).get(side) or {}
                if t.get("id") is None:
                    t = euro_team(nm)
                for k in team_keys(nm):
                    key2team[k] = t
                if not any(k in big5 for k in team_keys(nm, t.get("name"), t.get("shortName"))):
                    others[t["id"]] = (nm, t)
    return euro_team, others


def add_other_domestic(cal, others, now):
    """5大リーグ以外のクラブの国内リーグ・国内カップの日程を ESPN から足す。所属リーグが分からないクラブの集合を返す。"""
    if not others:
        return set()
    from concurrent.futures import ThreadPoolExecutor
    slugs = [s for s, _, _ in OTHER_LEAGUES]
    with ThreadPoolExecutor(max_workers=8) as ex:
        lists = dict(zip(slugs, ex.map(src.espn_teams, slugs)))
    members, espn_name = {}, {}
    for slug, label, country in OTHER_LEAGUES:
        rows = lists.get(slug) or []
        for tid, (nm, t) in others.items():
            if tid in members:
                continue
            cands = [x for x in (nm, t.get("name"), t.get("shortName")) if x]
            # リーグ内でいちばん名前が近いクラブ1つに決める（「Club Brugge」と「Cercle Brugge」を取り違えない）
            best, best_s = None, 0.0
            for row in rows:
                sc = max((teams_ja.similarity(c, x) for x in row if x for c in cands), default=0.0)
                sc += 0.01 * any(teams_ja.norm(x) == teams_ja.norm(c) for x in row if x for c in cands)
                if sc > best_s:
                    best, best_s = row, sc
            if best and best_s >= 0.85:
                members[tid] = country
                espn_name[tid] = {x for x in best if x}
    uncovered = set(others) - set(members)
    countries = set(members.values())
    d_from, d_to = (now - timedelta(days=12)).date(), (now + timedelta(days=12)).date()
    added, used = 0, []
    for slug, label, country in OTHER_LEAGUES + OTHER_CUPS:
        if country not in countries:
            continue
        mine = {tid: others[tid] for tid, c in members.items() if c == country}
        events = src.espn_events(slug, d_from, d_to)
        if events is None:
            continue
        used.append(slug)
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            st = (((comp.get("status") or ev.get("status") or {}).get("type")) or {}).get("name", "")
            if "POSTPONED" in st or "CANCELED" in st or "CANCELLED" in st:
                continue
            try:
                when = iso(ev.get("date") or comp.get("date"))
            except Exception:  # noqa: BLE001
                continue
            for c in comp.get("competitors", []):
                tt = c.get("team") or {}
                names = [x for x in (tt.get("displayName"), tt.get("shortDisplayName"), tt.get("name"), tt.get("location")) if x]
                tid = next((oid for oid in mine if espn_name[oid] & set(names)), None)
                if tid is not None and an.add_to_calendar(cal, tid, when, label):
                    added += 1
    src.status["espn_other"] = f"{len(members)}/{len(others)}クラブの国内日程（{','.join(used)}・{added}試合）" + \
        (f"、日程なし {len(uncovered)}クラブ" if uncovered else "")
    print(f"[INFO] 5大リーグ以外のクラブ: {src.status['espn_other']} 不明: {[others[u][0] for u in uncovered]}")
    return uncovered


def add_cup_dates(cal, all_fd, now, extra_keys=None):
    """国内カップ戦・EL・ECL の日程を ESPN から取り、休養日数のカレンダーに足す。"""
    key2id = dict(extra_keys or {})
    for m in all_fd:
        for side in ("homeTeam", "awayTeam"):
            t = m.get(side) or {}
            if t.get("id") is None:
                continue
            for k in team_keys(t.get("name"), t.get("shortName")):
                key2id.setdefault(k, t["id"])
    d_from, d_to = (now - timedelta(days=12)).date(), (now + timedelta(days=12)).date()
    summary, ok, added = {}, 0, 0
    for slug, label in CUPS:
        events = src.espn_events(slug, d_from, d_to)
        if events is None:
            continue
        ok += 1
        dates = set()
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            st = (((comp.get("status") or ev.get("status") or {}).get("type")) or {}).get("name", "")
            if "POSTPONED" in st or "CANCELED" in st or "CANCELLED" in st:
                continue
            try:
                when = iso(ev.get("date") or comp.get("date"))
            except Exception:  # noqa: BLE001
                continue
            dates.add(when.date().isoformat())
            for c in comp.get("competitors", []):
                t = c.get("team") or {}
                tid = next((key2id[k] for k in team_keys(t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("location")) if k in key2id), None)
                if tid is not None and an.add_to_calendar(cal, tid, when, label):
                    added += 1
        summary[slug] = [len(events), min(dates) if dates else None, max(dates) if dates else None]
    src.status["espn"] = f"OK（{ok}/{len(CUPS)}大会・{added}試合を追加）" if ok else "取得できず（リーグ戦・CLのみで計算）"
    src.status["espn_detail"] = summary
    print(f"[INFO] カップ戦・EL: {src.status['espn']} {summary}")


ESPN_SLUG = {
    "soccer_uefa_europa_league": "uefa.europa", "soccer_uefa_champs_league": "uefa.champions",
    "soccer_epl": "eng.1", "soccer_spain_la_liga": "esp.1", "soccer_italy_serie_a": "ita.1",
    "soccer_germany_bundesliga": "ger.1", "soccer_france_ligue_one": "fra.1",
    "soccer_spain_copa_del_rey": "esp.copa_del_rey", "soccer_germany_dfb_pokal": "ger.dfb_pokal",
    "soccer_italy_coppa_italia": "ita.coppa_italia", "soccer_fa_cup": "eng.fa", "soccer_england_efl_cup": "eng.league_cup",
}


def _regular_time(c):
    """前後半（90分）の得点。linescores が無ければ None。"""
    ls = c.get("linescores") or []
    try:
        if len(ls) >= 2:
            return int(float(ls[0].get("value", 0))) + int(float(ls[1].get("value", 0)))
    except (TypeError, ValueError, AttributeError):
        pass
    return None


def _score(v):
    if isinstance(v, dict):
        v = v.get("value", v.get("displayValue"))
    return int(float(v))


def settle_from_espn(recs):
    """ESPN の結果で精算。ESPN 自体が取れなかった大会の sport キーを返す。"""
    failed, groups = set(), {}
    for rec in recs:
        slug = ESPN_SLUG.get(rec["sport"])
        if not slug:
            failed.add(rec["sport"])
            continue
        day = iso(rec["kickoff"]).astimezone(timezone.utc).date()
        groups.setdefault((slug, day), []).append(rec)
    for (slug, day), rs in groups.items():
        body = src.espn_day(slug, day)
        if body is None:
            failed.update(r["sport"] for r in rs)
            continue
        for ev in body.get("events", []) or []:
            comp = (ev.get("competitions") or [{}])[0]
            st = ((comp.get("status") or ev.get("status") or {}).get("type")) or {}
            if not st.get("completed"):
                continue
            sides = {}
            extra = any(x in (st.get("name") or "") for x in ("AET", "PEN", "EXTRA"))
            for c in comp.get("competitors", []):
                t = c.get("team") or {}
                names = [t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("location")]
                keys = set(team_keys(*names))
                sides[c.get("homeAway")] = (keys, c.get("score"), _regular_time(c), [n for n in names if n])
            if "home" not in sides or "away" not in sides:
                continue

            def same(name, side):
                if set(team_keys(name)) & side[0]:
                    return True
                return max((teams_ja.similarity(name, n) for n in side[3]), default=0) >= 0.8

            for rec in rs:
                if rec.get("status") != "pending":
                    continue
                if same(rec["home_en"], sides["home"]) and same(rec["away_en"], sides["away"]):
                    h_side, a_side = sides["home"], sides["away"]
                elif same(rec["home_en"], sides["away"]) and same(rec["away_en"], sides["home"]):
                    h_side, a_side = sides["away"], sides["home"]  # データ元でホーム/アウェイが逆
                else:
                    continue
                if True:
                    try:
                        hg, ag = _score(h_side[1]), _score(a_side[1])
                        if extra:
                            # 延長・PK戦は90分の結果で判定（90分は必ず同点）
                            rh, ra = h_side[2], a_side[2]
                            hg, ag = (rh, ra) if (rh is not None and ra is not None and rh == ra) else (min(hg, ag), min(hg, ag))
                        hs.apply_result(rec, hg, ag)
                        if extra:
                            rec["et"] = True
                    except (TypeError, ValueError):
                        pass
    return failed


def cup_team(name, top):
    """カップ戦のチーム名が1部リーグのチームなら football-data のチーム情報を返す。"""
    for k in team_keys(name):
        if k in top:
            return top[k]
    return None


# 現地時間：国内の試合はリーグ・カップの国、CL・EL はホームのクラブの国（5大リーグにいなければ下の表、なければ中央ヨーロッパ時間）
LEAGUE_TZ = {"PL": "Europe/London", "FAC": "Europe/London", "EFLC": "Europe/London", "PD": "Europe/Madrid", "CDR": "Europe/Madrid",
             "SA": "Europe/Rome", "CI": "Europe/Rome", "BL1": "Europe/Berlin", "DFB": "Europe/Berlin", "FL1": "Europe/Paris"}
TEAM_TZ = {}
for _tz, _names in {
    "Europe/London": "セルティック,レンジャーズ,ハーツ,アバディーン,ハイバーニアン",
    "Europe/Lisbon": "ベンフィカ,ポルト,スポルティング,ブラガ,ヴィトーリア",
    "Europe/Istanbul": "ガラタサライ,フェネルバフチェ,ベシクタシュ,トラブゾンスポル,バシャクシェヒル",
    "Europe/Athens": "オリンピアコス,PAOK,パナシナイコス,AEK",
    "Asia/Nicosia": "パフォス,アポエル,オモニア,アポロン",
    "Europe/Kyiv": "シャフタール,ディナモ・キーウ",
    "Europe/Bucharest": "FCSB,CFRクルージュ",
    "Europe/Sofia": "ルドゴレツ",
    "Asia/Jerusalem": "マッカビ・テルアビブ,マッカビ・ハイファ",
    "Europe/Helsinki": "HJK",
    "Europe/Riga": "RFS",
    "Asia/Baku": "カラバフ",
    "Asia/Almaty": "カイラト",
}.items():
    for _n in _names.split(","):
        TEAM_TZ[_n] = _tz


def match_tz(m, top_key2team):
    if m["league"] in LEAGUE_TZ:
        return LEAGUE_TZ[m["league"]]
    h = m["home"]
    keys = team_keys(h.get("name_en"), h.get("fd_name"))
    for code, top in top_key2team.items():
        if code in LEAGUE_TZ and any(k in top for k in keys):
            return LEAGUE_TZ[code]
    return TEAM_TZ.get(h.get("name_ja"), "Europe/Paris")


def local_label(kickoff_iso, tz):
    """現地の時刻。日本と日付が違うときは日付も付ける。"""
    ko = datetime.fromisoformat(kickoff_iso)
    loc, jst = ko.astimezone(ZoneInfo(tz)), ko.astimezone(JST)
    return loc.strftime("%H:%M") if loc.date() == jst.date() else f"{loc.month}/{loc.day} {loc:%H:%M}"


def team_keys(*names):
    keys = []
    for n in names:
        if not n:
            continue
        t = teams_ja.resolve(n)
        keys.append(("t", t.idx) if t else ("n", teams_ja.norm(n)))
    return keys


def settle_history(hist, now, all_fd, odds_key="", allow_odds=True):
    """結果待ちの試合を精算。football-data → ESPN（どちらも無料）→ 取れない大会だけ Odds API（allow_odds の時のみ）。"""
    fd_by_id = {m["id"]: m for m in all_fd}
    no_fd, done = [], 0
    for rec in hs.pending(hist, now):
        fm = fd_by_id.get(rec.get("fd_id")) if rec.get("fd_id") else None
        if fm:
            if fm.get("status") == "FINISHED" and an._ft(fm):
                hs.apply_result(rec, *an._ft(fm))
                done += 1
            elif fm.get("status") in ("POSTPONED", "CANCELLED"):
                rec["status"] = "void"
            else:
                no_fd.append(rec)  # football-data の反映待ち → ESPN で確認
        else:
            no_fd.append(rec)
    need_scores = settle_from_espn(no_fd) if no_fd else set()
    if allow_odds and odds_key:
        for sport in sorted(need_scores):
            scores = {s["id"]: s for s in src.odds_scores(odds_key, sport)}
            for rec in hs.pending(hist, now):
                s = scores.get(rec["id"])
                if s and s.get("completed") and s.get("scores"):
                    sc = {x["name"]: int(x["score"]) for x in s["scores"]}
                    if rec["home_en"] in sc and rec["away_en"] in sc:
                        hs.apply_result(rec, sc[rec["home_en"]], sc[rec["away_en"]])
    for rec in hs.pending(hist, now, hours=96):
        rec["status"] = "unknown"
    left = len(hs.pending(hist, now))
    print(f"[INFO] 結果待ち（キックオフから1.7時間以上）: 残り {left} 試合")
    return left


def results_only():
    """朝の「結果だけ更新」。Odds API は使わない（クレジット消費なし）。"""
    fd_key = os.environ.get("FOOTBALL_DATA_KEY", "").strip()
    now = now_jst()
    hist_path = os.path.join(DATA, "history.json")
    hist = hs.load(hist_path)
    pend = hs.pending(hist, now)
    print(f"[INFO] {now:%Y-%m-%d %H:%M} JST 結果だけ更新 / 結果待ち {len(pend)} 試合")
    fd_codes = {lg[1]: lg[3] for lg in LEAGUES if lg[3]}
    all_fd = []
    if fd_key or src.MOCK_DIR:
        for code in sorted({fd_codes[r["league"]] for r in pend if r.get("fd_id") and r.get("league") in fd_codes}):
            all_fd += (src.fd_matches(fd_key, code) or {}).get("matches", [])
    if pend:
        settle_history(hist, now, all_fd, allow_odds=False)
    hist["results_checked"] = now.isoformat(timespec="minutes")
    hs.save(hist_path, hist, now)
    print(f"[INFO] 結果の確認完了: {sum(1 for r in pend if r.get('status') != 'pending')} 試合を更新")


def prune_archive(now):
    folder = os.path.join(DATA, "archive")
    limit = (now - timedelta(days=ARCHIVE_DAYS)).date().isoformat()
    dates = []
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".json") or fn == "index.json":
            continue
        d = fn[:-5]
        if d < limit:
            os.remove(os.path.join(folder, fn))
        else:
            dates.append(d)
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(dates, reverse=True), f)


def notify(webhook, payload, site_url):
    if not webhook:
        return
    picks = [m for m in payload["matches"] if m["rating"]["stars"] >= 4]
    lines = [f"⚽ 予想を更新しました（{payload['generated_jst']}）", f"{payload['slate_label']}：{len(payload['matches'])}試合"]
    for m in picks[:8]:
        fav = m["home"] if m["fav"] == "h" else m["away"]
        side = {"dashi": "出し", "back": "バック"}.get(m["rating"]["side"], "見送り")
        lines.append(f"・{'★' * m['rating']['stars']} {m['home']['name_ja']}×{m['away']['name_ja']} "
                     f"{fav['name_ja']}<{m['line']['est_label']}> {side}（{m['kickoff_jst']}）")
    if not picks:
        lines.append("★4以上の試合はありません")
    if site_url:
        lines.append(site_url)
    req = urllib.request.Request(webhook, data=json.dumps({"content": "\n".join(lines)}).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "User-Agent": "soccer-yosou"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:  # noqa: BLE001
        print(f"[WARN] Discord 通知失敗: {e}")


if __name__ == "__main__":
    if os.environ.get("RESULTS_ONLY", "").strip() == "1":
        results_only()
    else:
        main()
