"""日本式ハンデ（0/5, 0半6, 1.2, 1半7 など）の計算。

ハンデは「指数 k」（1分刻み、1分 = 0.05点相当）で扱う。
  k = 20*N + Y        → N/Y（N=0 は「0/Y」、N>=1 は「N.Y」） … 本命が N点差勝ちのとき 出しが Y割負け
  k = 20*N + 10 + Y   → N半Y                                   … 本命が (N+1)点差勝ちのとき 出しが (10-Y)割勝ち
例: 0/5 = 5, 0半 = 10, 0半6 = 16, 1.0 = 20, 1.2 = 22, 1半 = 30, 1半7 = 37
アジアンハンデ換算は -k/20（0/5 = -0.25、0半5 = -0.75、1.5 = -1.25）。

settle(k, m) は「出し側」の精算値（+1 全勝ち / +0.4 4割勝ち / 0 返金 / -0.3 3割負け / -1 全負け）。
m は本命（出し側）から見た得点差。バック側は符号を反転するだけ。
"""
import re
import unicodedata

MAX_K = 100  # 5点差まで
MARGIN_RANGE = 10  # 得点差分布は -10..+10


def label(k: int) -> str:
    n, r = divmod(int(k), 20)
    if r < 10:
        if n == 0:
            return "0" if r == 0 else f"0/{r}"
        return f"{n}.{r}"
    y = r - 10
    return f"{n}半" if y == 0 else f"{n}半{y}"


def parse(text):
    """ユーザー入力（全角・半角どちらでも）を指数 k に。読めなければ None。"""
    if text is None:
        return None
    s = unicodedata.normalize("NFKC", str(text)).strip()
    s = s.strip("<>＜＞()（）[]【】 ")
    s = s.replace("ハン", "半").replace("はん", "半").replace(" ", "")
    if not s:
        return None
    m = re.fullmatch(r"(\d+)半(\d)?", s)
    if m:
        n = int(m.group(1))
        y = int(m.group(2) or 0)
        return 20 * n + 10 + y
    m = re.fullmatch(r"(\d+)[./](\d)", s)
    if m:
        return 20 * int(m.group(1)) + int(m.group(2))
    m = re.fullmatch(r"(\d+)", s)
    if m:
        return 20 * int(m.group(1))
    return None


def settle(k: int, m: int) -> float:
    n, r = divmod(int(k), 20)
    if r < 10:
        if m > n:
            return 1.0
        if m == n:
            return -r / 10.0
        return -1.0
    y = r - 10
    if m > n + 1:
        return 1.0
    if m == n + 1:
        return (10 - y) / 10.0
    return -1.0


def settle_text(v: float) -> str:
    if v >= 0.999:
        return "全勝ち"
    if v <= -0.999:
        return "全負け"
    if abs(v) < 1e-9:
        return "返金(引分け)"
    w = round(abs(v) * 10)
    return f"{w}割勝ち" if v > 0 else f"{w}割負け"


def margin_index(m: int) -> int:
    return m + MARGIN_RANGE


def metrics(margin_dist, k: int, side: str = "dashi", payout: float = 1.95) -> dict:
    """margin_dist: 長さ21の配列（index 0 が -10点差）。side: 'dashi' か 'back'。"""
    full_win = part_win = push = part_lose = full_lose = 0.0
    win_equiv = ev = 0.0
    partial_note = {}
    for i, p in enumerate(margin_dist):
        if p <= 0:
            continue
        m = i - MARGIN_RANGE
        s = settle(k, m)
        if side == "back":
            s = -s
        win_equiv += p * s
        ev += p * (s * (payout - 1.0) if s > 0 else s)
        if s >= 0.999:
            full_win += p
        elif s > 1e-9:
            part_win += p
            partial_note[settle_text(s)] = partial_note.get(settle_text(s), 0.0) + p
        elif s > -1e-9:
            push += p
        elif s > -0.999:
            part_lose += p
            partial_note[settle_text(s)] = partial_note.get(settle_text(s), 0.0) + p
        else:
            full_lose += p
    return {
        "full_win": full_win,
        "part_win": part_win,
        "push": push,
        "part_lose": part_lose,
        "full_lose": full_lose,
        "get": full_win + part_win,  # 貰いがある確率（一部勝ち含む）
        "no_loss": full_win + part_win + push,
        "win_equiv": win_equiv,  # 手数料なしの勝ち換算（+0.1 = 1割分有利）
        "ev": ev,  # 払戻倍率込みの期待値
        "partial": partial_note,
    }


def fair_line(margin_dist) -> int:
    """出し・バックがちょうど五分になる指数（勝ち換算が0に一番近いライン）。"""
    best_k, best = 0, 9.0
    for k in range(0, MAX_K + 1):
        we = metrics(margin_dist, k)["win_equiv"]
        if abs(we) < best:
            best, best_k = abs(we), k
    return best_k


def ah_equiv(k: int) -> float:
    return -k / 20.0
