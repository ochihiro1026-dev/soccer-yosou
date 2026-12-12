"""設定値。GitHub の Settings → Secrets and variables → Actions → Variables で上書きできるものは env から読む。"""
import os
from datetime import timedelta, timezone

JST = timezone(timedelta(hours=9))


def _env_int(name, default):
    v = os.environ.get(name, "").strip()
    try:
        return int(v) if v else default
    except ValueError:
        return default


def _env_float(name, default):
    v = os.environ.get(name, "").strip()
    try:
        return float(v) if v else default
    except ValueError:
        return default


# (The Odds API の sport key, 表示名, football-data.org のコード or None)
LEAGUES = [
    ("soccer_epl", "PL", "プレミア", "PL"),
    ("soccer_spain_la_liga", "PD", "ラ・リーガ", "PD"),
    ("soccer_italy_serie_a", "SA", "セリエA", "SA"),
    ("soccer_germany_bundesliga", "BL1", "ブンデス", "BL1"),
    ("soccer_france_ligue_one", "FL1", "リーグアン", "FL1"),
    ("soccer_uefa_champs_league", "CL", "CL", "CL"),
    ("soccer_uefa_europa_league", "EL", "EL", None),  # football-data 無料枠に EL は無い
]

# 国内カップ戦（1部リーグのチームが出る試合だけ予想する）
# (The Odds API の sport key, 表示コード, 表示名, そのチームが1部かを判定するリーグの football-data コード)
CUP_LEAGUES = [
    ("soccer_spain_copa_del_rey", "CDR", "国王杯", "PD"),
    ("soccer_germany_dfb_pokal", "DFB", "DFBポカール", "BL1"),
    ("soccer_italy_coppa_italia", "CI", "コッパ・イタリア", "SA"),
    ("soccer_fa_cup", "FAC", "FA杯", "PL"),
    ("soccer_england_efl_cup", "EFLC", "カラバオ杯", "PL"),
]

# 推定ハンデへの上乗せ（単位: 分。1分 = 0.05点）。0 = その時のオッズから出したラインをそのまま使う
# 朝のオッズから推定しても夜の本ハンデは出し側が高く付くことが多い → 出しのハンデを少し高めに見積もる
STRICT_BUMP = _env_int("STRICT_BUMP", 0)

# 勝ったときの払戻倍率（勝ち分から10%控除 → 1.90）。期待値の表示にだけ使い、★評価は控除なしの勝ち換算で計算
PAYOUT_RATE = _env_float("PAYOUT_RATE", 1.90)

# 逆（バック）を検討してよい「本ハンデが推定より重い」幅（単位: 分）
BACK_HEAVY = _env_int("BACK_HEAVY", 2)  # 2段（ラインの2目盛り）

# オッズ取得設定（クレジット消費 = 市場数 × 地域数 / 試合のあるリーグごと）
ODDS_REGIONS = os.environ.get("ODDS_REGIONS", "").strip() or "eu"
ODDS_MARKETS = os.environ.get("ODDS_MARKETS", "").strip() or "h2h,totals"
# 朝6時の更新は勝敗オッズだけ（1大会1クレジット）。夜18時は ODDS_MARKETS（オーバー/アンダー込み）
ODDS_MARKETS_MORNING = os.environ.get("ODDS_MARKETS_MORNING", "").strip() or "h2h"

# AI 解説（Web 検索つきのときだけ使う）
AI_MAX_MATCHES = _env_int("AI_MAX_MATCHES", 30)
AI_RUN_HOURS = os.environ.get("AI_RUN_HOURS", "").strip() or "18"  # 締切前の18時だけ（費用を抑える）
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-flash-latest"
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "").strip() or "claude-sonnet-5-5"

# Dixon-Coles の低スコア補正（負の値ほど引分けが増える）
DC_RHO = -0.06

# 休養日数用に日程だけ取る大会（ESPN の公開データ。キー不要）
CUPS = [
    ("eng.league_cup", "カラバオ杯"), ("eng.fa", "FA杯"), ("esp.copa_del_rey", "国王杯"),
    ("ita.coppa_italia", "コッパ・イタリア"), ("ger.dfb_pokal", "DFBポカール"), ("fra.coupe_de_france", "フランス杯"),
    ("uefa.europa", "EL"), ("uefa.europa.conf", "ECL"), ("esp.super_cup", "スーペルコパ"), ("ita.super_cup", "スーペルコッパ"),
]

# 5大リーグ以外のクラブ（CL・EL）の国内リーグ・国内カップ（ESPN。2026-12 に使えることを確認したもの）
# (ESPN slug, 表示名, 国)。チェコ・クロアチア・セルビア・ウクライナ・ポーランド・ハンガリー・ブルガリア・
# スロバキア・スロベニア・カザフスタン・アゼルバイジャン・フィンランドは ESPN に日程がないので「休養は不明」にする
OTHER_LEAGUES = [
    ("por.1", "ポルトガル1部", "por"), ("ned.1", "オランダ1部", "ned"), ("sco.1", "スコットランド1部", "sco"),
    ("tur.1", "トルコ1部", "tur"), ("bel.1", "ベルギー1部", "bel"), ("gre.1", "ギリシャ1部", "gre"),
    ("aut.1", "オーストリア1部", "aut"), ("sui.1", "スイス1部", "sui"), ("den.1", "デンマーク1部", "den"),
    ("nor.1", "ノルウェー1部", "nor"), ("swe.1", "スウェーデン1部", "swe"), ("rou.1", "ルーマニア1部", "rou"),
    ("isr.1", "イスラエル1部", "isr"), ("cyp.1", "キプロス1部", "cyp"), ("irl.1", "アイルランド1部", "irl"),
    ("nir.1", "北アイルランド1部", "nir"), ("mlt.1", "マルタ1部", "mlt"),
]
OTHER_CUPS = [
    ("por.taca.portugal", "ポルトガル杯", "por"), ("ned.cup", "オランダ杯", "ned"),
    ("sco.tennents", "スコティッシュ杯", "sco"), ("sco.cis", "スコティッシュ・リーグ杯", "sco"),
]

HISTORY_DAYS = 120
ARCHIVE_DAYS = 45
