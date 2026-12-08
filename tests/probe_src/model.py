"""市場オッズ → 得点分布（Dixon-Coles 補正つきポアソン）。

方針（ユーザーの希望）: ブックメーカーのオッズ・ハンデは疲労・攻守・選手情報まで織り込んだ世界的に信用できる基準なので、
それをそのまま基準にする。自前の補正で市場と差をつけない。
"""
import math
from statistics import median

from config import DC_RHO

MAXG = 10


def _pois(lam):
    out = [math.exp(-lam)]
    for k in range(1, MAXG + 1):
        out.append(out[-1] * lam / k)
    return out


def score_matrix(lh, la, rho=DC_RHO):
    ph, pa = _pois(lh), _pois(la)
    mat = [[ph[i] * pa[j] for j in range(MAXG + 1)] for i in range(MAXG + 1)]
    mat[0][0] *= max(0.0, 1 - lh * la * rho)
    mat[0][1] *= max(0.0, 1 + lh * rho)
    mat[1][0] *= max(0.0, 1 + la * rho)
    mat[1][1] *= max(0.0, 1 - rho)
    tot = sum(sum(r) for r in mat)
    return [[v / tot for v in r] for r in mat]


def outcome_probs(mat):
    h = d = a = 0.0
    for i, row in enumerate(mat):
        for j, p in enumerate(row):
            if i > j:
                h += p
            elif i == j:
                d += p
            else:
                a += p
    return h, d, a


def total_over(mat, line):
    """totals ライン（x.5 / 整数）の「オーバー勝ちの割合（返金除く）」"""
    over = under = 0.0
    for i, row in enumerate(mat):
        for j, p in enumerate(row):
            t = i + j
            if t > line + 1e-9:
                over += p
            elif t < line - 1e-9:
                under += p
    s = over + under
    return over / s if s > 0 else 0.5


def devig(prices):
    inv = [1.0 / p for p in prices]
    s = sum(inv)
    return [x / s for x in inv], s - 1.0


def consensus_1x2(books):
    """books: [{'key','h','d','a'}] → (確率h,d,a, 使った基準)。Pinnacle があれば優先、無ければ各社の中央値。"""
    pin = [b for b in books if b["key"] == "pinnacle"]
    if pin:
        (h, d, a), _ = devig([pin[0]["h"], pin[0]["d"], pin[0]["a"]])
        return (h, d, a), "Pinnacle"
    rows = [devig([b["h"], b["d"], b["a"]])[0] for b in books]
    h, d, a = (median(r[i] for r in rows) for i in range(3))
    s = h + d + a
    return (h / s, d / s, a / s), f"{len(books)}社の中央値"


def consensus_totals(totals):
    """totals: [{'key','point','over','under'}] → (line, over確率) or None。x.5 と整数ラインのみ使う。"""
    usable = [t for t in totals if abs((t["point"] * 2) - round(t["point"] * 2)) < 1e-9]
    if not usable:
        return None
    pin = [t for t in usable if t["key"] == "pinnacle"]
    if pin:
        t = pin[0]
        (o, _u), _ = devig([t["over"], t["under"]])
        return t["point"], o
    # 一番多いラインを採用
    lines = {}
    for t in usable:
        lines.setdefault(t["point"], []).append(t)
    point = max(lines, key=lambda p: len(lines[p]))
    vals = [devig([t["over"], t["under"]])[0][0] for t in lines[point]]
    return point, median(vals)


def fit_lambdas(ph, pa, over=None, prior_total=2.7):
    """1X2（と totals があればオーバー確率）に合う λ_home, λ_away を探す。"""

    def loss(lh, la):
        mat = score_matrix(lh, la)
        h, _d, a = outcome_probs(mat)
        e = (h - ph) ** 2 + (a - pa) ** 2
        if over:
            line, po = over
            e += 0.6 * (total_over(mat, line) - po) ** 2
        else:
            e += 0.0005 * (lh + la - prior_total) ** 2  # ほぼ効かない弱い事前
        return e

    best = (9.0, 1.4, 1.1)
    for step_i, step in enumerate((0.1, 0.02, 0.004)):
        if step_i == 0:
            grid_h = [0.2 + i * step for i in range(int((4.2 - 0.2) / step) + 1)]
            grid_a = grid_h
        else:
            _, ch, ca = best
            span = step * 5
            grid_h = [max(0.05, ch - span + i * step) for i in range(11)]
            grid_a = [max(0.05, ca - span + i * step) for i in range(11)]
        for lh in grid_h:
            for la in grid_a:
                e = loss(lh, la)
                if e < best[0]:
                    best = (e, lh, la)
    return round(best[1], 3), round(best[2], 3)


def margin_dist(mat, fav="h"):
    """本命から見た得点差の分布（長さ21、index 0 が -10）。"""
    dist = [0.0] * 21
    for i, row in enumerate(mat):
        for j, p in enumerate(row):
            m = (i - j) if fav == "h" else (j - i)
            m = max(-10, min(10, m))
            dist[m + 10] += p
    return dist


def predicted_scores(mat, probs):
    """本線 = 一番ありそうな結果（勝/分/負）の中で最も出やすいスコア、対抗 = 2番目の結果の中で最も出やすいスコア。
    得点を少なめに見積もりがちなので、確率差が1割以内なら得点の多いスコアを優先する。"""
    h, d, a = probs
    order = sorted([("h", h), ("d", d), ("a", a)], key=lambda x: -x[1])

    def best_in(kind):
        cands = []
        for i, row in enumerate(mat):
            for j, p in enumerate(row):
                if (kind == "h" and i > j) or (kind == "d" and i == j) or (kind == "a" and i < j):
                    cands.append((p, i, j))
        cands.sort(key=lambda x: -x[0])
        top = cands[0]
        for c in cands[1:4]:
            if c[0] >= top[0] * 0.9 and c[1] + c[2] > top[1] + top[2]:
                top = c
        return {"score": f"{top[1]}-{top[2]}", "p": round(top[0], 4)}

    return {"main": best_in(order[0][0]), "alt": best_in(order[1][0])}


def extras(mat):
    o25 = btts = 0.0
    for i, row in enumerate(mat):
        for j, p in enumerate(row):
            if i + j >= 3:
                o25 += p
            if i > 0 and j > 0:
                btts += p
    return {"over25": round(o25, 3), "btts": round(btts, 3)}
