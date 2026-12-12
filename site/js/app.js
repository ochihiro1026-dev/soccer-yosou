/* サッカー予想ブック 画面表示 */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (x, d) => (x * 100).toFixed(d || 0) + "%";
  const sgn = (x) => (x >= 0 ? "+" : "") + (x * 100).toFixed(1) + "%";
  const starStr = (n) => "★".repeat(n) + "☆".repeat(5 - n);
  const SIDE_JA = { dashi: "出し", back: "バック", pass: "見送り" };
  let DATA = null, HIST = null, reviewDays = 30, reviewAll = false;
  // 表示するリーグ（複数選択。空 = すべて）。選んだ組み合わせは端末に保存して次回も使う
  let selLeagues = new Set();
  function activeLeagues() {
    const present = new Set(DATA.matches.map((m) => m.league));
    const eff = [...selLeagues].filter((l) => present.has(l));
    return eff.length ? new Set(eff) : null; // null = すべて
  }

  // 会員版（members/）は まとめ・振り返りタブなし。同じ端末で自分用と混ざらないよう保存場所も分ける
  const MEMBERS = document.documentElement.dataset.mode === "members";
  const DB = document.documentElement.dataset.base;
  const BASE = DB != null ? DB : MEMBERS ? "../" : "", PFX = MEMBERS ? "m:" : "";
  const LS = {
    get(k) { try { return JSON.parse(localStorage.getItem(PFX + k)); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(PFX + k, JSON.stringify(v)); } catch (e) { /* 保存できない環境 */ } },
    del(k) { try { localStorage.removeItem(PFX + k); } catch (e) { /* noop */ } },
    keys() { try { return Object.keys(localStorage).filter((k) => (MEMBERS ? k.indexOf("m:") === 0 : k.indexOf("m:") !== 0)).map((k) => k.slice(PFX.length)); } catch (e) { return []; } },
  };
  const hhKey = (id) => "sy:hh:" + id;
  const favKey = (id) => "sy:fav:" + id;
  const isFav = (id) => !!LS.get(favKey(id));
  const BETS_KEY = "sy:bets";
  const loadBets = () => LS.get(BETS_KEY) || {};
  const saveBets = (b) => LS.set(BETS_KEY, b);
  const openBet = new Set();
  const UNIT = 10000; // 金額は1万円単位で入力（1 = ¥10,000）
  let HIST_BY_ID = {};
  const yen = (n) => "¥" + Math.abs(Math.round(n)).toLocaleString("ja-JP");
  const sYen = (n) => (Math.round(n) > 0 ? "+" : Math.round(n) < 0 ? "-" : "±") + yen(n);
  const cls = (n) => (Math.round(n) > 0 ? "win" : Math.round(n) < 0 ? "lose" : "push");
  const LEAGUE_ORDER = ["PL", "PD", "SA", "BL1", "FL1", "CL", "EL", "FAC", "EFLC", "CDR", "CI", "DFB"];
  const CUP_CODES = ["FAC", "EFLC", "CDR", "CI", "DFB"];

  function toast(msg) {
    const t = $("#toast"); t.textContent = msg; t.classList.add("on");
    setTimeout(() => t.classList.remove("on"), 1600);
  }

  // ------------------------------------------------------------ 計算まわり
  const teamOf = (m, side) => (side === "h" ? m.home : m.away);
  const other = (side) => (side === "h" ? "a" : "h");
  const distFor = (m, dashiSide) => (dashiSide === m.fav ? m.margin : JH.flip(m.margin));

  function evaluate(m, k, dashiSide, isActual) {
    let ctx = m.ctx;
    const flipped = dashiSide !== m.fav;
    if (flipped) ctx = Object.assign({}, m.ctx, { c: 0, p_fav_win: m.prob[dashiSide], k_est: k, k_fair: null, back_ng: 0, dog_strong: false, fav_w: m.ctx.dog_w, dog_w: m.ctx.fav_w,
      fav_home: false, fav_rest: m.ctx.dog_rest, dog_rest: m.ctx.fav_rest, fav_euro_gap: null, fav_euro_comp: null });
    const r = JH.rate(distFor(m, dashiSide), k, ctx, isActual, DATA.settings.payout);
    if (flipped && r.reasons[0] && r.reasons[0].indexOf("逆条件の対象外") === 0) r.reasons[0] = "逆条件の対象外（格下側を出しにした場合）";
    return r;
  }

  function current(m) {
    const saved = LS.get(hhKey(m.id));
    if (saved && saved.k != null) {
      return { k: saved.k, side: saved.side || m.fav, actual: true, r: evaluate(m, saved.k, saved.side || m.fav, true) };
    }
    return { k: m.line.est, side: m.fav, actual: false, r: evaluate(m, m.line.est, m.fav, false) };
  }

  function describe(k) {
    const n = Math.floor(k / 20), r = k % 20;
    const mg = (x) => (x === 0 ? "引分け" : x + "点差勝ち");
    if (r < 10) {
      if (r === 0) return n === 0 ? "勝てば全勝ち・引分けは返金" : (n + 1) + "点差以上で全勝ち・" + n + "点差勝ちは返金";
      return (n + 1) + "点差以上で全勝ち・" + mg(n) + "で" + r + "割負け";
    }
    const y = r - 10;
    if (y === 0) return (n + 1) + "点差以上で全勝ち・" + (n === 0 ? "引分け以下" : mg(n) + "以下") + "は全負け";
    return (n + 2) + "点差以上で全勝ち・" + (n + 1) + "点差勝ちで" + (10 - y) + "割勝ち";
  }

  function metricText(mt) {
    const parts = ["全勝ち <b>" + pct(mt.full_win) + "</b>"];
    if (mt.part_win > 0.0005) parts.push("一部勝ち <b>" + pct(mt.part_win) + "</b>");
    if (mt.push > 0.0005) parts.push("返金 <b>" + pct(mt.push) + "</b>");
    if (mt.part_lose > 0.0005) parts.push("一部負け <b>" + pct(mt.part_lose) + "</b>");
    parts.push("貰い <b>" + pct(mt.get) + "</b>");
    parts.push("勝ち換算 <b>" + sgn(mt.win_equiv) + "</b>");
    return parts.map((p) => "<span>" + p + "</span>").join("");
  }

  // ------------------------------------------------------------ 予想カード
  function teamLabel(t) {
    const rk = t.rank ? '<span class="rk">(' + t.rank + "位" + (t.n ? "/" + t.n : "") + (t.pts != null ? "・勝点" + t.pts : "") + ")</span>" : "";
    return esc(t.name_ja) + rk;
  }

  function formHTML(f) {
    if (!f || !f.length) return '<span class="muted">-</span>';
    const ja = { W: "勝", D: "分", L: "負" };
    return '<span class="form">' + f.map((x) => '<span class="' + x + '">' + ja[x] + "</span>").join("") + "</span>";
  }

  function formText(t) {
    const j = (f) => f.map((z) => ({ W: "勝", D: "分", L: "負" }[z])).join("");
    if (t.form_lg || t.form_eu) return [t.form_lg ? "リーグ" + j(t.form_lg.f) : "", t.form_eu ? t.form_eu.c + j(t.form_eu.f) : ""].filter(Boolean).join(" ");
    return t.form && t.form.length ? j(t.form) : "";
  }

  function teamDetail(t, venueName, lg) {
    const rows = [];
    const compName = lg === "CL" || lg === "EL" ? lg : "リーグ戦";
    const rankLabel = lg === "CL" || lg === "EL" ? lg + "順位" : CUP_CODES.indexOf(lg) >= 0 ? "リーグ順位" : "順位";
    if (t.rank) rows.push([rankLabel, t.rank + "位（" + t.n + "チーム中）"]);
    if (t.pts != null) rows.push(["勝点", t.pts + "（" + t.played + "試合）"]);
    if (t.played != null) rows.push(["成績", t.w + "勝" + t.d + "分" + t.l + "敗"]);
    if (t.gf != null) rows.push(["得失点", t.gf + " / " + t.ga]);
    if (t.venue_rec) {
      const v = t.venue_rec;
      rows.push([venueName, v.w + "勝" + v.d + "分" + v.l + "敗 " + v.gf + "-" + v.ga]);
    }
    if (t.stats) rows.push(["平均得失", t.stats[0].toFixed(2) + " / " + t.stats[1].toFixed(2) + (t.venue && t.venue !== venueName ? "<br><small>" + esc(t.venue) + "の平均</small>" : "")]);
    if (t.form_lg || t.form_eu) {
      rows.push(["#h", "直近5試合<small>右が最新</small>"]);
      if (t.form_lg) rows.push(["リーグ", formHTML(t.form_lg.f)]);
      if (t.form_eu) rows.push([esc(t.form_eu.c), formHTML(t.form_eu.f)]);
    } else rows.push(["直近5", formHTML(t.form) + (t.form && t.form.length ? "<br><small>" + esc(compName) + "・右が最新</small>" : "")]);
    if (t.rest != null) rows.push(["休養", "中" + Math.max(0, t.rest - 1) + "日" + (t.prev_match ? "<br><small>前 " + esc(t.prev_match.date) + " " + esc(t.prev_match.comp) + "</small>" : "")]);
    else if (t.rest_note) rows.push(["休養", "不明<br><small>" + esc(t.rest_note) + "</small>"]);
    if (t.next_gap != null) rows.push(["次戦", t.next_gap + "日後" + (t.next_match ? "<br><small>" + esc(t.next_match.date) + " " + esc(t.next_match.comp) + "</small>" : "")]);
    if (!t.rank && !t.stats) rows.push(["データ", '<span class="muted">取得できず</span>']);
    return "<div><h5>" + esc(t.name_ja) + "</h5>" + rows.map((r) => r[0] === "#h" ? '<div class="kvh">' + r[1] + "</div>" : '<div class="kv"><span>' + r[0] + "</span><span>" + r[1] + "</span></div>").join("") + "</div>";
  }

  function aiHTML(ai) {
    if (!ai) return "";
    const f = [["欠場・復帰", ai.absences], ["ターンオーバー", ai.rotation], ["主審", ai.referee], ["動機・日程", ai.motivation],
      ["その他", ai.other], ["海外の予想", ai.previews]].filter((x) => x[1]);
    const src = (ai.sources || []).map((s) => '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.title || s.url) + "</a>").join("<br>");
    return '<details><summary>AIの事前調査' + (ai.star_adj ? "（★" + (ai.star_adj > 0 ? "+1" : "-1") + "）" : "") + '</summary><div class="dbody ai">' +
      (ai.summary ? "<p><b>総評</b><br>" + esc(ai.summary) + "</p>" : "") +
      f.map((x) => "<p><b>" + x[0] + "</b><br>" + esc(x[1]) + "</p>").join("") +
      (src ? '<div class="src">参照元：<br>' + src + "</div>" : "") +
      '<div class="src">' + esc(ai.model || "") + "</div></div></details>";
  }

  // ------------------------------------------------------------ 欠場・復帰
  const ABS_K = { susp: "停止", out: "欠場", doubt: "微妙", return: "復帰" };
  function absDetail(p) {
    const s = [];
    if (p.reason) s.push(p.reason);
    if (p.kind === "doubt" && p.chance != null) s.push("出場確率" + p.chance + "%");
    if ((p.kind === "out" || p.kind === "susp") && p.back) s.push(p.back);
    if (p.kind === "out" && p.streak >= 1) s.push(p.streak + "試合欠場中");
    if (p.kind === "return" && p.streak != null) s.push(p.streak >= 1 ? (p.streak >= Math.max(4, Math.ceil((p.of || 0) / 2)) ? "長期離脱から復帰・" : "") + "前節まで" + p.streak + "試合欠場" : "復帰間近");
    if (p.kind === "return" && p.chance != null && p.chance < 100) s.push("出場確率" + p.chance + "%");
    return s.join("・");
  }
  function absTeam(ab, side, t) {
    const list = ab[side] || [], now = list.filter((p) => p.kind !== "long"), lg = list.filter((p) => p.kind === "long");
    const li = now.map((p) => '<li><span class="k ' + p.kind + '">' + ABS_K[p.kind] + "</span>" + esc(p.name) +
      (p.key ? '<span class="key">主力</span>' : "") + ((p.goals || 0) >= 3 ? '<span class="key">' + p.goals + "点</span>" : "") +
      (absDetail(p) ? ' <span class="sub">（' + esc(absDetail(p)) + "）</span>" : "") + "</li>").join("");
    return '<div class="tm"><b>' + esc(t.name_ja) + "</b>" + (li ? "<ul>" + li + "</ul>" : '<span class="sub">　' + (ab[side + "_none"] ? "未発表" : "主な欠場なし") + "</span>") +
      (lg.length ? '<div class="long">長期離脱（織り込み済み）：' + lg.map((p) => esc(p.name)).join("、") + "</div>" : "") + "</div>";
  }
  // 一言メモ（タグ）用の要約：主力が何人・どのポジションでいないか
  const POS_ORDER = ["FW", "MF", "DF", "GK"];
  function absGroups(m, side) {
    const ab = m.absences, keyed = ab.keyed || ab.src === "FPL";
    const list = (ab[side] || []).filter((p) => p.kind !== "long");
    const nm = (p) => { const x = [p.pos, (p.goals || 0) >= 3 ? p.goals + "点" : "", p.kind === "doubt" && p.chance != null ? p.chance + "%" : ""].filter(Boolean).join("・"); return p.name + (x ? "(" + x + ")" : ""); };
    const posStr = (arr) => { const c = {}; arr.forEach((p) => { if (p.pos) c[p.pos] = (c[p.pos] || 0) + 1; }); const s = POS_ORDER.filter((k) => c[k]).map((k) => k + c[k]).join("・"); return s ? "（" + s + "）" : ""; };
    const out = [];
    [["susp", "出場停止", "ab-out"], ["out", "欠場", "ab-out"], ["doubt", "出場微妙", ""], ["return", "復帰見込み", "ab-ret"]].forEach(([k, label, cls]) => {
      const arr = list.filter((p) => p.kind === k), main = keyed ? arr.filter((p) => p.key) : arr;
      if (!main.length) return;
      const rest = arr.length - main.length;
      const head = (keyed ? "主力" : "") + label + main.length + "人" + posStr(main);
      out.push({ cls: cls, k: k, text: head + "：" + main.map(nm).join("、") + (rest && (k === "out" || k === "susp") ? "　ほか控え" + rest + "人" : "") });
    });
    if (keyed && !out.some((g) => g.k === "out" || g.k === "susp")) out.unshift({ cls: "ab-none", k: "none", text: "主力の欠場なし" });
    return out;
  }
  function absTags(m) {
    if (!m.absences) return [];
    const sides = m.fav === "h" ? ["home", "away"] : ["away", "home"];
    const tags = [];
    sides.forEach((side) => {
      const role = (side === "home") === (m.fav === "h") ? "本命" : "格下";
      absGroups(m, side).forEach((g) => tags.push('<span class="tag ' + g.cls + '">' + role + esc(m[side].name_ja) + " " + esc(g.text) + "</span>"));
    });
    return tags;
  }
  function absSummaryLines(m) {
    if (!m.absences) return [];
    return ["home", "away"].map((side) => m[side].name_ja + "：" + absGroups(m, side).map((g) => g.text).join("／"));
  }
  // 前の試合での本命の主力の出場時間（プレミアは公式ファンタジーから自動）
  function prevMinHTML(m) {
    const pm = m.prev_minutes;
    if (!pm || !pm.note) return "";
    return '<div class="abs"><div class="abs-t">前の試合の出場時間（本命） <small>（' + (pm.src === "FPL" ? "プレミア公式ファンタジー" : esc(pm.src || "")) + "）</small></div>" +
      "<div>" + esc(pm.note) + "</div>" +
      (pm.fav_rested === true ? '<div class="sub">→ 主力を休ませていたので、中2日の逆条件は数えない</div>' : pm.fav_rested === false ? '<div class="sub">→ 主力が出ていたので、中2日の逆条件をそのまま数える</div>' : "") + "</div>";
  }
  function absHTML(m) {
    const ab = m.absences;
    if (!ab) return "";
    return '<div class="abs"><div class="abs-t">欠場・出場停止・復帰 <small>（' + absSrc(ab) + "）</small></div>" +
      absTeam(ab, "home", m.home) + absTeam(ab, "away", m.away) + "</div>";
  }
  function absSrc(ab) {
    return ab.src === "FPL" ? "プレミア公式ファンタジー" : ab.src === "AI" ? "AIがニュースを検索・誤りがあることも" : ab.src === "Claude" ? "Claude調べ" : esc(ab.src);
  }
  function absText(m) {
    const ab = m.absences;
    if (!ab) return [];
    const one = (side, t) => {
      const now = (ab[side] || []).filter((p) => p.kind !== "long");
      return t.name_ja + "：" + (now.length ? now.map((p) => ABS_K[p.kind] + " " + p.name + (p.key ? "(主力)" : "") + (absDetail(p) ? "〔" + absDetail(p) + "〕" : "")).join("、") : "主な欠場なし");
    };
    const lg = ["home", "away"].map((s) => (ab[s] || []).filter((p) => p.kind === "long").map((p) => p.name)).flat();
    return [one("home", m.home), one("away", m.away)].concat(lg.length ? ["長期離脱（織り込み済み）：" + lg.join("、")] : []);
  }

  // 朝6時の推定ハンデ（18時の更新で表示）
  function morningText(m) {
    const mo = m.line && m.line.morning;
    if (!mo || mo.label == null) return "";
    if (mo.fav !== m.fav) return "（朝6時 " + (mo.fav_ja || "") + "<" + mo.label + ">・本命が入れ替わり）";
    const d = m.line.est - mo.k;
    return "（朝6時 <" + mo.label + ">" + (d > 0 ? "・" + d + "分重く" : d < 0 ? "・" + (-d) + "分軽く" : "・変わらず") + "）";
  }
  function morningHTML(m) {
    const t = morningText(m);
    return t ? '<div class="morning">' + esc(t) + "</div>" : "";
  }

  function hhOut(m, cur) {
    if (!cur.actual) return "";
    const r = cur.r, dt = teamOf(m, cur.side), bt = teamOf(m, other(cur.side));
    const recD = r.side === "dashi" ? " pick" : "", recB = r.side === "back" ? " pick b" : "";
    // 推定ハンデでの判定と比べて、どう変わったか
    const est = evaluate(m, m.line.est, m.fav, false);
    const sj = (x) => x.side === "pass" ? "見送り" : SIDE_JA[x.side] + "★" + x.stars;
    let chg, cls;
    if (est.side !== r.side) { chg = "推定ハンデでは" + sj(est) + " → 本ハンデでは" + sj(r) + "に変わりました"; cls = "flip"; }
    else if (est.stars !== r.stars) { chg = "推定ハンデでは" + sj(est) + " → ★" + r.stars + "に" + (r.stars > est.stars ? "上がりました" : "下がりました"); cls = r.stars > est.stars ? "up" : "down"; }
    else { chg = "推定ハンデの判定（" + sj(est) + "）と同じ"; cls = "same"; }
    const diff = cur.side === m.fav ? cur.k - m.line.est : null;
    const diffTxt = diff == null ? "格下側を出しにしたライン" : diff === 0 ? "推定ハンデと同じライン" : "推定ハンデ（公正）<" + m.line.est_label + ">より" + Math.abs(diff) + "段" + (diff > 0 ? "重い" : "軽い");
    return '<div class="hh-out"><div class="hh-v">本ハンデ<' + esc(cur.side === m.fav ? JH.label(cur.k) : JH.label(cur.k)) + '>での判定：<b>' + (r.side === "pass" ? "見送り" : SIDE_JA[r.side] + " " + starStr(r.stars)) + "</b></div>" +
      '<div class="hh-chg ' + cls + '">' + esc(chg) + "</div>" +
      '<div class="muted">' + esc(diffTxt) + "　" + esc(describe(cur.k)) + "</div>" +
      '<div class="sides"><div class="side' + recD + '"><h4>出し ' + esc(dt.name_ja) + (r.side === "dashi" ? " " + starStr(r.stars) : "") + "</h4>" +
      "全勝ち " + pct(r.dashi.full_win) + " / 貰い " + pct(r.dashi.get) + "<br>勝ち換算 " + sgn(r.dashi.win_equiv) + " / 期待値 " + sgn(r.dashi.ev) + "</div>" +
      '<div class="side' + recB + '"><h4>バック ' + esc(bt.name_ja) + (r.side === "back" ? " " + starStr(r.stars) : "") + "</h4>" +
      "全勝ち " + pct(r.back.full_win) + " / 貰い " + pct(r.back.get) + "<br>勝ち換算 " + sgn(r.back.win_equiv) + " / 期待値 " + sgn(r.back.ev) + "</div></div></div>";
  }

  function cardHTML(m) {
    const cur = current(m), r = cur.r;
    const dashiT = teamOf(m, cur.side);
    const hcH = cur.side === "h" ? '<span class="hc' + (cur.actual ? " act" : "") + '">&lt;' + JH.label(cur.k) + "&gt;</span>" : "";
    const hcA = cur.side === "a" ? '<span class="hc' + (cur.actual ? " act" : "") + '">&lt;' + JH.label(cur.k) + "&gt;</span>" : "";
    const pill = r.side === "pass" ? '<span class="pill pass">' + (cur.actual ? '<span class="hon">本</span>' : "") + "見送り</span>"
      : '<span class="pill ' + r.side + '">' + (cur.actual ? '<span class="hon">本</span>' : "") + SIDE_JA[r.side] + ' <span class="st">' + starStr(r.stars) + "</span></span>";
    const p = m.prob, o = m.odds;
    const ref = o.pinnacle ? "Pinnacle " + o.pinnacle.h.toFixed(2) + " / " + o.pinnacle.d.toFixed(2) + " / " + o.pinnacle.a.toFixed(2) + "　"
      : "";
    const est = m.line, favT = teamOf(m, m.fav);
    const tags = m.flags.map((f) => '<span class="tag">' + esc(f) + "</span>").concat(
      m.back_ng.map((f) => '<span class="tag ng">逆NG：' + esc(f) + "</span>")).join("");
    const chk = m.checklist;
    const chkHTML = chk.items.length ? '<ul class="chk">' + chk.items.map((i) => "<li>" + (i.ok ? '<span class="ok">✓</span> ' : '<span class="no">✗</span> ') + esc(i.label) + "</li>").join("") + "</ul>" +
      (chk.combo ? '<div class="desc">格下の攻撃不足＋守備崩壊＋本命の好調がそろっているので4項目扱い</div>' : "") : '<div class="muted">データ不足で判定できず</div>';
    const savedSel = cur.side;
    return '<article class="card" data-id="' + esc(m.id) + '">' +
      '<div class="c-top"><span><span class="lg">' + esc(m.league_ja) + "</span>" + koHTML(m) + '</span><span class="ctr">' +
      '<button class="fav' + (isFav(m.id) ? " on" : "") + '" data-act="fav" aria-label="お気に入り">' + (isFav(m.id) ? "♥" : "♡") + "</button>" + pill + "</span></div>" +
      '<div class="matchline">' + teamLabel(m.home) + hcH + '<span class="x">×</span>' + teamLabel(m.away) + hcA + "</div>" +
      '<div class="bar"><div style="width:' + pct(p.h, 1) + ';background:var(--h)">' + pct(p.h) + '</div><div style="width:' + pct(p.d, 1) + ';background:var(--d)">' + pct(p.d) +
      '</div><div style="width:' + pct(p.a, 1) + ';background:var(--a)">' + pct(p.a) + "</div></div>" +
      '<div class="odds">' + ref + "平均 " + o.avg.h.toFixed(2) + " / " + o.avg.d.toFixed(2) + " / " + o.avg.a.toFixed(2) + "（" + o.books + "社" + (o.updated ? "・" + esc(o.updated) + "時点" : "") + "）</div>" +
      '<div class="grid2"><div class="box"><div class="t">推定ハンデ' + (est.est !== est.fair ? "（+" + (est.est - est.fair) + "分）" : "") + '</div><div class="v">' + esc(favT.name_ja) + "&lt;" + esc(est.est_label) + "&gt;" + (est.est !== est.fair ? " <small>オッズ上 " + esc(est.fair_label) + "</small>" : "") + morningHTML(m) + "</div></div>" +
      '<div class="box"><div class="t">予想スコア</div><div class="v">' + esc(m.scores.main.score) + " <small>対抗 " + esc(m.scores.alt.score) + "</small></div></div></div>" +
      '<div class="desc">' + (cur.actual ? "本ハンデ" : "推定ハンデ") + "で出し（" + esc(dashiT.name_ja) + "）：" + esc(describe(cur.k)) + "</div>" +
      '<div class="metrics">' + metricText(r.dashi) + "</div>" +
      '<div class="hh"><div class="hh-row"><input inputmode="text" autocomplete="off" placeholder="本ハンデ" value="' + (cur.actual ? esc(JH.label(cur.k)) : "") + '" data-act="hh">' +
      '<select data-act="side"><option value="h"' + (savedSel === "h" ? " selected" : "") + ">出し " + esc(m.home.name_ja) + '</option><option value="a"' + (savedSel === "a" ? " selected" : "") + ">出し " + esc(m.away.name_ja) + "</option></select>" +
      '<button class="btn small" data-act="calc">計算</button>' + (cur.actual ? '<button class="btn small" data-act="clear">消す</button>' : "") + "</div>" + hhOut(m, cur) + "</div>" + betBlock(m, cur) +
      (r.reasons.length ? '<ul class="reasons">' + r.reasons.slice(0, 5).map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>" : "") +
      (tags ? '<div class="tags">' + tags + "</div>" : "") +
      "<details><summary>" + (m.absences ? "データ・欠場・大勝チェック" : "データ・大勝チェック") + "</summary><div class=\"dbody\">" +
      '<div class="teams2">' + teamDetail(m.home, "ホーム", m.league) + teamDetail(m.away, "アウェイ", m.league) + "</div>" +
      (m.absences ? '<div class="tags">' + absTags(m).join("") + "</div>" + absHTML(m) : "") + prevMinHTML(m) +
      '<div class="sec-t">大勝チェック（本命 ' + esc(favT.name_ja) + "）：" + chk.count + "/" + chk.total + "</div>" + chkHTML +
      '<div class="sec-t">試合データ</div>' +
      '<div class="kv"><span>主審</span><span>' + esc(m.referee || "未発表") + "</span></div>" +
      '<div class="kv"><span>想定得点（市場から逆算）</span><span>' + m.lambda.h.toFixed(2) + " - " + m.lambda.a.toFixed(2) + "（計" + m.xg_total + "）</span></div>" +
      '<div class="kv"><span>2.5点オーバー / 両チーム得点</span><span>' + pct(m.extras.over25) + " / " + pct(m.extras.btts) + "</span></div>" +
      (o.totals ? '<div class="kv"><span>市場のオーバー' + o.totals.point + "</span><span>" + pct(o.totals.over_prob) + "</span></div>" : "") +
      '<div class="kv"><span>確率の基準</span><span>' + esc(o.basis) + "</span></div>" +
      '<div class="kv"><span>最高オッズ</span><span>' + o.best.h.toFixed(2) + " / " + o.best.d.toFixed(2) + " / " + o.best.a.toFixed(2) + "</span></div>" +
      "</div></details>" + aiHTML(m.ai) +
      '<div class="actions"><button class="btn small" data-act="copy">' + (MEMBERS ? "この試合をコピー" : "この試合をコピー（Claudeに深掘り依頼用）") + "</button></div>" +
      "</article>";
  }

  // ------------------------------------------------------------ 買った試合の記録
  function betPickText(b, home, away) {
    const dashiName = b.dashi === "h" ? home : away, otherName = b.dashi === "h" ? away : home;
    return b.pick === "dashi" ? "出し " + dashiName + "<" + JH.label(b.k) + ">" : "バック " + otherName + "（" + dashiName + "<" + JH.label(b.k) + ">）";
  }

  function betBlock(m, cur) {
    const b = loadBets()[m.id];
    let html = "";
    if (b) {
      html = '<div class="betbox on"><span>🧾 購入済み：' + esc(betPickText(b, m.home.name_ja, m.away.name_ja)) + " <b>" + yen(b.stake) + "</b></span>" +
        '<button class="btn small" data-act="bet-open">変更</button><button class="btn small" data-act="bet-del">取消</button></div>';
    } else if (!openBet.has(m.id)) {
      html = '<div class="betbox"><button class="btn small" data-act="bet-open">🧾 買った（金額を記録）</button></div>';
    }
    if (openBet.has(m.id)) {
      const k = b ? b.k : cur.k, dashi = b ? b.dashi : cur.side;
      const pick = b ? b.pick : (cur.r.side === "back" ? "back" : "dashi");
      const units = (b ? b.stake : (LS.get("sy:lastStake") || UNIT)) / UNIT;
      html += '<div class="betform">' +
        (!b && !cur.actual ? '<div class="hint">本ハンデが入っていないので推定ハンデを入れています。実際のハンデに直してください。</div>' : "") +
        '<div class="row"><label>ハンデ</label><input data-f="k" value="' + esc(JH.label(k)) + '" autocomplete="off">' +
        '<select data-f="dashi"><option value="h"' + (dashi === "h" ? " selected" : "") + ">出し " + esc(m.home.name_ja) + '</option><option value="a"' + (dashi === "a" ? " selected" : "") + ">出し " + esc(m.away.name_ja) + "</option></select></div>" +
        '<div class="row"><label>買い目</label><select data-f="pick"><option value="dashi"' + (pick === "dashi" ? " selected" : "") + '>出し側を買った</option><option value="back"' + (pick === "back" ? " selected" : "") + ">バック側を買った</option></select></div>" +
        '<div class="row"><label>金額</label><input data-f="stake" type="number" inputmode="decimal" min="0.1" step="any" value="' + esc(units) + '"> 万円' +
        [1, 2, 3, 5].map((n) => '<button class="btn small" data-act="bet-unit" data-n="' + n + '">' + n + "</button>").join("") + "</div>" +
        '<div class="actions"><button class="btn primary small" data-act="bet-save">保存</button><button class="btn small" data-act="bet-cancel">やめる</button></div></div>';
    }
    return html;
  }

  function saveBetFromCard(card, m) {
    const k = JH.parse(card.querySelector('[data-f="k"]').value);
    const dashi = card.querySelector('[data-f="dashi"]').value;
    const pick = card.querySelector('[data-f="pick"]').value;
    const stake = Math.round(+String(card.querySelector('[data-f="stake"]').value).normalize("NFKC") * UNIT);
    if (k == null) { toast("ハンデが読めません（例: 0半6, 0/5, 1.2）"); return false; }
    if (!(stake > 0)) { toast("金額を入れてください"); return false; }
    const bets = loadBets();
    bets[m.id] = {
      id: m.id, slate: m.slate, kickoff: m.kickoff, kickoff_jst: m.kickoff_jst, league_ja: m.league_ja,
      home: m.home.name_ja, away: m.away.name_ja, dashi: dashi, k: k, pick: pick, stake: stake,
      payout: (DATA && DATA.settings.payout) || 1.9, created: (bets[m.id] && bets[m.id].created) || Date.now(), manual: (bets[m.id] || {}).manual || null,
    };
    saveBets(bets);
    LS.set("sy:lastStake", stake);
    saveHH(m, k, dashi);
    toast("記録しました");
    return true;
  }

  function betResult(b) {
    const r = HIST_BY_ID[b.id];
    const res = b.manual || (r && r.status === "final" ? r.result : null);
    if (res) {
      const mg = b.dashi === "h" ? res.h - res.a : res.a - res.h;
      let s = JH.settle(b.k, mg);
      if (b.pick === "back") s = -s;
      const pnl = s > 0 ? b.stake * s * ((b.payout || 1.9) - 1) : b.stake * s;
      return { status: "final", s: s, pnl: Math.round(pnl), res: res, manual: !!b.manual };
    }
    if (r && r.status === "void") return { status: "void", s: 0, pnl: 0 };
    return { status: "pending", pnl: 0 };
  }

  // ------------------------------------------------------------ 収支タブ
  // 1週間 = 日曜の夜〜翌週日曜の朝（日曜〜土曜の「夜〜翌朝」7回分）
  function weekStart(d) {
    const dt = new Date(d + "T00:00:00Z");
    dt.setUTCDate(dt.getUTCDate() - dt.getUTCDay());
    return dt.toISOString().slice(0, 10);
  }
  const weekLabel = (w) => md(w) + "(日)夜〜" + md(addDays(w, 7)) + "(日)朝";
  const inWeek = (b, w) => b.slate >= w && b.slate <= addDays(w, 6);
  function md(d) { const x = new Date(d + "T00:00:00Z"); return (x.getUTCMonth() + 1) + "/" + x.getUTCDate(); }
  function mdw(d) { const x = new Date(d + "T00:00:00Z"); return md(d) + "(" + "日月火水木金土"[x.getUTCDay()] + ")"; }
  function addDays(d, n) { const x = new Date(d + "T00:00:00Z"); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); }
  function todaySlate() {
    const now = new Date(Date.now() + 9 * 3600e3);
    if (now.getUTCHours() < 12) now.setUTCDate(now.getUTCDate() - 1); // 正午までは「昨夜〜今朝」を今日として扱う
    return now.toISOString().slice(0, 10);
  }
  function aggBets(list) {
    const o = { n: 0, stake: 0, pnl: 0, win: 0, lose: 0, push: 0, pend: 0, pendStake: 0 };
    list.forEach((b) => {
      if (b.R.status === "pending") { o.pend++; o.pendStake += b.stake; return; }
      o.n++; o.stake += b.stake; o.pnl += b.R.pnl;
      if (b.R.pnl > 0) o.win++; else if (b.R.pnl < 0) o.lose++; else o.push++;
    });
    return o;
  }
  function sumBox(title, a) {
    return '<div class="box"><div class="t">' + title + '</div><div class="v ' + cls(a.pnl) + '">' + (a.n ? sYen(a.pnl) : "—") + "</div>" +
      '<div class="s">' + (a.n ? a.n + "件 投資" + yen(a.stake) + "・回収率" + pct((a.stake + a.pnl) / a.stake) : "記録なし") + (a.pend ? "<br>結果待ち " + a.pend + "件 " + yen(a.pendStake) : "") + "</div></div>";
  }
  function chartSVG(bets) {
    const days = {};
    bets.filter((b) => b.R.status !== "pending").forEach((b) => { days[b.slate] = (days[b.slate] || 0) + b.R.pnl; });
    const ks = Object.keys(days).sort();
    if (ks.length < 2) return "";
    let cum = 0;
    const pts = ks.map((k) => (cum += days[k]));
    const lo = Math.min(0, ...pts), hi = Math.max(0, ...pts), span = hi - lo || 1;
    const W = 320, H = 120, P = 6;
    const x = (i) => P + (i * (W - 2 * P)) / (pts.length - 1), y = (v) => P + ((hi - v) * (H - 2 * P)) / span;
    const line = pts.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join(" ");
    const last = pts[pts.length - 1];
    return '<div class="chart"><div class="t muted" style="font-size:11px">累計収支の推移（' + md(ks[0]) + "〜" + md(ks[ks.length - 1]) + "）</div>" +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none"><line x1="0" x2="' + W + '" y1="' + y(0).toFixed(1) + '" y2="' + y(0).toFixed(1) + '" stroke="#cfd5d0" stroke-dasharray="3 3"/>' +
      '<path d="' + line + '" fill="none" stroke="' + (last >= 0 ? "#067647" : "#b42318") + '" stroke-width="2.2" vector-effect="non-scaling-stroke"/></svg></div>';
  }
  function installHint() {
    const standalone = window.navigator.standalone || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
    return standalone ? "" : '<div class="notice">📱 ホーム画面に追加するとアプリとして使えます（Safariの共有ボタン →「ホーム画面に追加」）。記録はアプリ側に保存されるので、追加したらアイコンから開いて記録してください。</div>';
  }

  function renderMoney() {
    const bets = Object.values(loadBets()).map((b) => Object.assign({}, b, { R: betResult(b) }));
    const wk = weekStart(todaySlate()), w1 = addDays(wk, -7), w2 = addDays(wk, -14);
    let html = installHint();
    html += '<div class="msum">' + sumBox("今週<br>" + weekLabel(wk), aggBets(bets.filter((b) => inWeek(b, wk)))) +
      sumBox("前週<br>" + weekLabel(w1), aggBets(bets.filter((b) => inWeek(b, w1)))) +
      sumBox("前々週<br>" + weekLabel(w2), aggBets(bets.filter((b) => inWeek(b, w2)))) + sumBox("累計<br>全期間", aggBets(bets)) + "</div>";
    if (!bets.length) {
      html += '<div class="empty">まだ記録がありません。<br>予想タブの各試合の「🧾 買った」から金額を記録すると、結果が出たあとに自動で収支を計算します（勝ちは10%控除）。</div>';
    } else {
      html += chartSVG(bets);
      const weeks = {};
      bets.forEach((b) => { (weeks[weekStart(b.slate)] = weeks[weekStart(b.slate)] || []).push(b); });
      html += '<div class="sec-t">週ごとの収支（日曜夜〜翌週日曜朝）</div><table class="tb"><tr><th>週</th><th>件数</th><th>投資</th><th>収支</th><th>回収率</th></tr>' +
        Object.keys(weeks).sort().reverse().map((w) => {
          const a = aggBets(weeks[w]);
          return "<tr><td>" + md(w) + "夜〜" + md(addDays(w, 7)) + "朝</td><td>" + a.n + (a.pend ? '<span class="muted">+' + a.pend + "</span>" : "") + "</td><td>" + yen(a.stake) +
            '</td><td class="' + cls(a.pnl) + '">' + (a.n ? sYen(a.pnl) : "—") + "</td><td>" + (a.n ? pct((a.stake + a.pnl) / a.stake) : "—") + "</td></tr>";
        }).join("") + "</table>";
      const days = {};
      bets.forEach((b) => { (days[b.slate] = days[b.slate] || []).push(b); });
      html += '<div class="sec-t">日ごとの記録</div>' + Object.keys(days).sort().reverse().map((d) => {
        const a = aggBets(days[d]);
        return '<div class="dayh"><span>' + mdw(d) + ' <span class="muted" style="font-weight:600">夜〜翌朝</span></span><span class="' + cls(a.pnl) + '">' + (a.n ? sYen(a.pnl) : "結果待ち") + "</span></div>" +
          days[d].sort((x, y) => x.kickoff.localeCompare(y.kickoff)).map(moneyRow).join("");
      }).join("");
    }
    html += '<div class="backup"><b>バックアップ</b><div class="desc">記録はこの端末（このアプリ）の中だけに保存されています。週1回くらいファイルに保存しておくと安心です（iCloud Drive などに保存できます）。</div>' +
      '<div class="actions"><button class="btn small" data-act="bk-share">ファイルに保存</button><button class="btn small" data-act="bk-copy">テキストでコピー</button>' +
      '<button class="btn small" data-act="bk-file">ファイルから復元</button><input type="file" id="bkFile" accept=".json,application/json,text/plain" style="display:none"></div>' +
      '<textarea id="bkText" placeholder="コピーしたバックアップを貼り付けて「貼り付けから復元」"></textarea><div class="actions"><button class="btn small" data-act="bk-paste">貼り付けから復元</button></div></div>';
    $("#moneyBody").innerHTML = html;
  }

  function moneyRow(b) {
    const R = b.R;
    let right = '<span class="muted">結果待ち</span>';
    if (R.status === "final") right = R.res.h + "-" + R.res.a + (R.manual ? "（手入力）" : "") + ' <span class="' + cls(R.pnl) + '">' + JH.settleText(R.s) + " " + sYen(R.pnl) + "</span>";
    else if (R.status === "void") right = '<span class="push">中止/延期 返金</span>';
    return '<div class="mrow" data-id="' + esc(b.id) + '"><div class="top"><span><span class="muted">' + esc(b.league_ja) + "</span> " + esc(b.home) + " × " + esc(b.away) + "</span><b>" + yen(b.stake) + "</b></div>" +
      "<div>" + esc(betPickText(b, b.home, b.away)) + "</div><div>" + right + "</div>" +
      '<div class="acts"><button class="btn small" data-act="m-stake">金額を変更</button><button class="btn small" data-act="m-manual">' + (R.status === "pending" || R.manual ? "結果を手入力" : "結果を直す") + '</button><button class="btn small" data-act="m-del">削除</button></div></div>';
  }

  function exportData() {
    const hh = {};
    LS.keys().filter((k) => k.indexOf("sy:hh:") === 0).forEach((k) => { hh[k] = LS.get(k); });
    return JSON.stringify({ app: "soccer-yosou", version: 1, exported: new Date().toISOString(), bets: loadBets(), hh: hh, lastStake: LS.get("sy:lastStake") });
  }
  function importData(text) {
    let d;
    try { d = JSON.parse(text); } catch (e) { toast("バックアップを読めませんでした"); return; }
    if (!d || d.app !== "soccer-yosou" || typeof d.bets !== "object") { toast("このアプリのバックアップではありません"); return; }
    const bets = loadBets(); let n = 0;
    Object.keys(d.bets).forEach((id) => { bets[id] = d.bets[id]; n++; });
    saveBets(bets);
    Object.keys(d.hh || {}).forEach((k) => { if (!LS.get(k)) LS.set(k, d.hh[k]); });
    if (d.lastStake && !LS.get("sy:lastStake")) LS.set("sy:lastStake", d.lastStake);
    toast(n + "件の記録を復元しました");
    renderMoney();
    if (DATA) renderList();
  }
  function shareBackup() {
    const text = exportData(), name = "yosou-backup-" + todaySlate() + ".json";
    let file = null;
    try { file = new File([text], name, { type: "application/json" }); } catch (e) { file = null; }
    if (file && navigator.canShare && navigator.canShare({ files: [file] })) {
      navigator.share({ files: [file], title: "予想ブック バックアップ" }).catch(() => {});
      return;
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "application/json" })); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
  }

  function bindMoney() {
    const body = $("#moneyBody");
    body.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]"); if (!b) return;
      const act = b.dataset.act;
      if (act === "bk-share") return shareBackup();
      if (act === "bk-copy") return copy(exportData());
      if (act === "bk-file") return $("#bkFile").click();
      if (act === "bk-paste") return importData($("#bkText").value);
      const row = b.closest(".mrow"); if (!row) return;
      const bets = loadBets(), bt = bets[row.dataset.id]; if (!bt) return;
      if (act === "m-stake") {
        const v = prompt("金額（万円。1 = ¥10,000、3 = ¥30,000）", bt.stake / UNIT);
        if (v == null) return;
        const n = Math.round(+String(v).normalize("NFKC") * UNIT); if (!(n > 0)) { toast("金額が読めません"); return; }
        bt.stake = n;
      } else if (act === "m-manual") {
        const v = prompt("最終スコアを「ホーム-アウェイ」で入力（例 2-1）。空欄で自動に戻す", bt.manual ? bt.manual.h + "-" + bt.manual.a : "");
        if (v == null) return;
        const mm = v.normalize("NFKC").match(/^\s*(\d+)\s*[-ー−–:]\s*(\d+)\s*$/);
        if (v.trim() === "") bt.manual = null;
        else if (mm) bt.manual = { h: +mm[1], a: +mm[2] };
        else { toast("例のように 2-1 の形で入れてください"); return; }
      } else if (act === "m-del") {
        if (!confirm(bt.home + "×" + bt.away + " の記録を削除しますか？")) return;
        delete bets[row.dataset.id];
      }
      saveBets(bets); renderMoney(); if (DATA) renderList();
    });
    body.addEventListener("change", (e) => {
      if (e.target.id !== "bkFile" || !e.target.files[0]) return;
      const r = new FileReader(); r.onload = () => importData(r.result); r.readAsText(e.target.files[0]);
    });
  }

  // ------------------------------------------------------------ まとめ（note 用のコピペ文）
  const pickKey = (id) => "sy:pick:" + id;
  const NOTE_KEY = "sy:note:settings";
  const NOTE_DEFAULT = {
    intro: "", outro: "※データは記事作成時点のオッズ・成績をもとにしています。", paywall: "intro", hc: "est", mode: "full",
    items: { prob: true, score: true, venue: true, form: true, rest: true, ref: false, abs: true },
  };
  const noteSettings = () => Object.assign({}, NOTE_DEFAULT, LS.get(NOTE_KEY) || {}, { items: Object.assign({}, NOTE_DEFAULT.items, (LS.get(NOTE_KEY) || {}).items || {}) });
  const LEAGUE_FULL = { PL: "プレミアリーグ", PD: "ラ・リーガ", SA: "セリエA", BL1: "ブンデスリーガ", FL1: "リーグアン", CL: "チャンピオンズリーグ", EL: "ヨーロッパリーグ",
    FAC: "FA杯", EFLC: "カラバオ杯", CDR: "国王杯", CI: "コッパ・イタリア", DFB: "DFBポカール" };

  function noteLine(m, st) {
    const saved = LS.get(hhKey(m.id));
    const useHon = st.hc === "hon" && saved && saved.k != null;
    const k = useHon ? saved.k : m.line.est, side = useHon ? saved.side : m.fav;
    return { k: k, side: side, label: useHon ? "ハンデ" : "推定ハンデ" };
  }

  function noteText() {
    const st = noteSettings();
    const picked = DATA.matches.map((m) => ({ m: m, p: LS.get(pickKey(m.id)) })).filter((x) => x.p && x.p.p);
    const d = DATA.slate, dt = new Date(d + "T00:00:00Z");
    const dl = (dt.getUTCMonth() + 1) + "/" + dt.getUTCDate() + "(" + "日月火水木金土"[dt.getUTCDay()] + ")";
    const SEP = "━━━━━━━━━━━━━━";
    const out = [(dt.getUTCMonth() + 1) + "月" + dt.getUTCDate() + "日海外サッカー予想 ハンデ付", ""];
    if (st.intro.trim()) out.push(st.intro.trim(), "");
    const cnt = { dashi: 0, back: 0, pass: 0 };
    picked.forEach((x) => cnt[x.p.p]++);
    out.push("掲載：" + picked.length + "試合" + (st.mode === "full" ? "（出し" + cnt.dashi + "・バック" + cnt.back + "・見送り" + cnt.pass + "）" : ""), "");
    const PAY = "▼▼▼ ここから有料 ▼▼▼";
    if (st.paywall === "intro" && picked.length) out.push(PAY, "");
    const byLg = {};
    picked.forEach((x) => { (byLg[x.m.league] = byLg[x.m.league] || []).push(x); });
    let n = 0;
    LEAGUE_ORDER.filter((l) => byLg[l]).forEach((l) => {
      out.push(SEP, "■ " + (LEAGUE_FULL[l] || l), SEP, "");
      byLg[l].sort((a, b) => a.m.kickoff.localeCompare(b.m.kickoff)).forEach((x) => {
        const m = x.m, h = m.home, a = m.away, ln = noteLine(m, st);
        const tl = (t) => t.name_ja + (t.rank ? "(" + t.rank + "位" + (t.n ? "/" + t.n : "") + (t.pts != null ? "・勝点" + t.pts : "") + ")" : "");
        out.push("▶ " + koLabel(m), tl(h) + " vs " + tl(a));
        if (st.mode === "full") out.push("・" + ln.label + "：" + teamOf(m, ln.side).name_ja + "<" + JH.label(ln.k) + ">");
        if (st.items.prob) out.push("・勝率：" + h.name_ja + pct(m.prob.h) + "／引分" + pct(m.prob.d) + "／" + a.name_ja + pct(m.prob.a));
        if (st.items.score) out.push("・予想スコア：" + m.scores.main.score + "（対抗 " + m.scores.alt.score + "）");
        if (st.items.venue) {
          const vr = (t, v) => t.venue_rec ? t.name_ja + "（" + v + "）" + t.venue_rec.w + "勝" + t.venue_rec.d + "分" + t.venue_rec.l + "敗・" + t.venue_rec.gf + "得点" + t.venue_rec.ga + "失点" : null;
          const parts = [vr(h, "ホーム"), vr(a, "アウェイ")].filter(Boolean);
          if (parts.length) out.push("・ホーム/アウェイ成績：" + parts.join("／"));
        }
        if (st.items.form) {
          const f = (t) => formText(t) ? t.name_ja + " " + formText(t) : null;
          const parts = [f(h), f(a)].filter(Boolean);
          if (parts.length) out.push("・直近5試合：" + parts.join("／"));
        }
        if (st.items.rest) {
          const rs = (t) => t.rest != null ? t.name_ja + " 中" + Math.max(0, t.rest - 1) + "日" + (t.prev_match ? "（" + t.prev_match.date + " " + t.prev_match.comp + "）" : "") : null;
          const parts = [rs(h), rs(a)].filter(Boolean);
          if (parts.length) out.push("・休養：" + parts.join("／"));
        }
        if (st.items.ref && m.referee) out.push("・主審：" + m.referee);
        if (st.items.abs && m.absences) absSummaryLines(m).forEach((x, i) => out.push((i ? "　" : "・欠場：") + x));
        if (x.p.c && x.p.c.trim()) out.push("💬 " + x.p.c.trim());
        if (st.mode === "full") {
          const pk = x.p.p === "dashi" ? "出し（" + teamOf(m, ln.side).name_ja + "）" : x.p.p === "back" ? "バック（" + teamOf(m, other(ln.side)).name_ja + "）" : "見送り";
          out.push("✅ 判定：" + pk);
        }
        out.push("");
        n++;
        if (st.paywall === "1" && n === 1 && picked.length > 1) out.push(PAY, "");
        if (st.paywall === "2" && n === 2 && picked.length > 2) out.push(PAY, "");
      });
    });
    if (st.outro.trim()) out.push(SEP, st.outro.trim());
    return { text: out.join("\n").replace(/\n{3,}/g, "\n\n").trim(), count: picked.length, leagues: LEAGUE_ORDER.filter((l) => byLg[l]), label: dl };
  }

  function tweetText(url) {
    const nt = noteText();
    const tags = nt.leagues.map((l) => "#" + (LEAGUE_FULL[l] || l).replace(/[・ ]/g, "")).join(" ");
    return "【" + nt.label + "】海外サッカー 今夜の注目" + nt.count + "試合のデータまとめを公開しました⚽" + (url ? "\n" + url : "") + "\n" + tags + " #サッカー予想";
  }

  function renderNote() {
    if (!DATA) { $("#noteBody").innerHTML = '<div class="empty">データがまだありません</div>'; return; }
    const st = noteSettings();
    let html = '<div class="desc" style="margin-bottom:8px">掲載したい試合で「出し・バック・見送り」をタップ（もう一度タップで外す）。チェックした試合だけが下のまとめ文に入ります。</div>';
    html += DATA.matches.map((m) => {
      const p = LS.get(pickKey(m.id)) || {}, ln = noteLine(m, st), cur = current(m);
      const seg = ["dashi", "back", "pass"].map((v) => '<button class="' + v + (p.p === v ? " on" : "") + '" data-pick="' + v + '">' + SIDE_JA[v] + "</button>").join("");
      return '<div class="pk' + (p.p ? " sel" : "") + '" data-id="' + esc(m.id) + '"><div class="muted">' + esc(m.league_ja) + " " + esc(koLabel(m)) +
        "　サイト評価 " + SIDE_JA[cur.r.side] + "★" + cur.r.stars + '</div><div class="mt">' + esc(m.home.name_ja) + " vs " + esc(m.away.name_ja) + "</div>" +
        "<div>" + esc(ln.label) + '：<span class="hc">' + esc(teamOf(m, ln.side).name_ja) + "&lt;" + esc(JH.label(ln.k)) + "&gt;</span></div>" +
        '<div class="seg">' + seg + "</div>" + (p.p ? '<input class="cm" data-cm="1" placeholder="ひとこと（任意。まとめ文に入ります）" value="' + esc(p.c || "") + '">' : "") + "</div>";
    }).join("") || '<div class="empty">この時間帯の対象試合はありません</div>';
    const ck = (k, label) => '<label><input type="checkbox" data-item="' + k + '"' + (st.items[k] ? " checked" : "") + ">" + label + "</label>";
    html += '<details class="nset"><summary>まとめ文の設定</summary><div class="dbody">' +
      '<label>前書き（毎回使い回し）</label><textarea data-set="intro" placeholder="例：今夜の注目カードをデータでまとめました。">' + esc(st.intro) + "</textarea>" +
      '<label>後書き</label><textarea data-set="outro">' + esc(st.outro) + "</textarea>" +
      '<label>有料ラインの目印</label><select data-set="paywall"><option value="none"' + (st.paywall === "none" ? " selected" : "") + '>入れない</option><option value="intro"' + (st.paywall === "intro" ? " selected" : "") +
      '>前書きの後（全試合を有料）</option><option value="1"' + (st.paywall === "1" ? " selected" : "") + '>1試合目の後（1試合は無料で見せる）</option><option value="2"' + (st.paywall === "2" ? " selected" : "") + ">2試合目の後</option></select>" +
      '<label>ハンデの表記</label><select data-set="hc"><option value="est"' + (st.hc === "est" ? " selected" : "") + '>推定ハンデ</option><option value="hon"' + (st.hc === "hon" ? " selected" : "") + ">本ハンデを入れた試合は本ハンデ</option></select>" +
      '<label>形式</label><select data-set="mode"><option value="full"' + (st.mode === "full" ? " selected" : "") + '>ハンデ・判定あり</option><option value="data"' + (st.mode === "data" ? " selected" : "") + ">データのみ（ハンデ・判定を外す）</option></select>" +
      '<label>載せる項目</label><div class="cks">' + ck("prob", "勝率") + ck("score", "予想スコア") + ck("venue", "ホーム/アウェイ成績") + ck("form", "直近5試合") + ck("rest", "休養") + ck("ref", "主審") + ck("abs", "欠場・復帰") + "</div>" +
      "</div></details>";
    const nt = noteText();
    html += '<div class="out"><b>まとめ文（' + nt.count + '試合）</b><pre id="noteText">' + esc(nt.text) + "</pre>" +
      '<div class="actions"><button class="btn primary" data-act="note-copy">まとめてコピー</button><button class="btn" data-act="note-share">共有</button></div>' +
      '<div class="desc">noteの編集画面に貼り付け → 「▼▼▼ ここから有料 ▼▼▼」の位置に有料エリアの線を引いて、この行は消してください。</div></div>';
    html += '<div class="out nset"><b>Xで告知</b><label>公開したnoteのURL</label><input type="url" data-set="url" placeholder="https://note.com/..." value="' + esc(LS.get("sy:note:url:" + DATA.slate) || "") + '">' +
      '<pre id="tweetText">' + esc(tweetText(LS.get("sy:note:url:" + DATA.slate) || "")) + "</pre>" +
      '<div class="actions"><button class="btn" data-act="tw-open">Xの投稿画面を開く</button><button class="btn" data-act="tw-copy">告知文をコピー</button></div></div>';
    $("#noteBody").innerHTML = html;
  }

  // ------------------------------------------------------------ ハンデ表（いつもの本ハンデの形：チーム名・ハンデ・試合時間だけ）
  const HT_KEY = "sy:htable:src", HT_DL_KEY = "sy:htable:dl:";

  function htText() {
    const src = LS.get(HT_KEY) || "est";
    const byLg = {};
    DATA.matches.slice().sort((a, b) => a.kickoff.localeCompare(b.kickoff)).forEach((m) => { (byLg[m.league] = byLg[m.league] || []).push(m); });
    const order = LEAGUE_ORDER.concat(Object.keys(byLg).filter((l) => LEAGUE_ORDER.indexOf(l) < 0)).filter((l) => byLg[l]);
    const out = ["締切時間：" + (LS.get(HT_DL_KEY + DATA.slate) || ""), ""];
    order.forEach((l) => {
      out.push("【" + byLg[l][0].league_ja + "】", "");
      byLg[l].forEach((m) => {
        const saved = LS.get(hhKey(m.id));
        const hon = src === "hon" && saved && saved.k != null;
        const k = hon ? saved.k : m.line.est, side = hon ? (saved.side || m.fav) : m.fav;
        const hc = k != null ? "<" + JH.label(k) + ">" + (src === "hon" && !hon ? "※推定" : "") : "";
        const tm = (String(m.kickoff_jst).match(/\d{1,2}:\d{2}/) || [""])[0];
        out.push(m.home.name_ja + (side === "h" ? hc : ""), "(" + tm + ")", m.away.name_ja + (side === "a" ? hc : ""), "");
      });
    });
    return out.join("\n").trim();
  }

  function renderHTable() {
    if (!DATA || !DATA.matches.length) { $("#htBody").innerHTML = '<div class="empty">この時間帯の対象試合はありません</div>'; return; }
    const src = LS.get(HT_KEY) || "est";
    const nHon = DATA.matches.filter((m) => { const s = LS.get(hhKey(m.id)); return s && s.k != null; }).length;
    $("#htBody").innerHTML = '<div class="out" style="margin-top:0"><div class="toolbar" style="margin:0"><b>' + esc(mdw(DATA.slate)) + " " + DATA.matches.length + "試合</b>" +
      '<select id="htSrc" style="margin-left:auto"><option value="est"' + (src === "est" ? " selected" : "") + ">推定ハンデ</option>" +
      '<option value="hon"' + (src === "hon" ? " selected" : "") + ">本ハンデ（入力済み " + nHon + "）</option></select></div>" +
      '<label class="htdl">締切時間 <input id="htDl" inputmode="numeric" placeholder="例 20:50" value="' + esc(LS.get(HT_DL_KEY + DATA.slate) || "") + '"></label>' +
      '<pre id="htText">' + esc(htText()) + "</pre>" +
      '<div class="actions"><button class="btn primary" data-act="ht-copy">まとめてコピー</button><button class="btn" data-act="ht-share">共有</button></div>' +
      '<div class="desc">ハンデは出し（本命）側のチーム名のすぐ後ろ。時間は日本時間。締切時間は入れた日の分だけ覚えておきます。「本ハンデ」にすると、入力した試合は本ハンデ、まだの試合は推定ハンデに「※推定」を付けて出します。</div></div>';
  }

  function bindHTable() {
    const body = $("#htBody");
    body.addEventListener("change", (e) => { if (e.target.id === "htSrc") { LS.set(HT_KEY, e.target.value); renderHTable(); } });
    body.addEventListener("input", (e) => {
      if (e.target.id !== "htDl") return;
      LS.set(HT_DL_KEY + DATA.slate, e.target.value.trim());
      $("#htText").textContent = htText();
    });
    body.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]"); if (!b) return;
      const t = htText();
      if (b.dataset.act === "ht-copy") copy(t);
      else if (b.dataset.act === "ht-share") { if (navigator.share) navigator.share({ text: t }).catch(() => {}); else copy(t); }
    });
  }

  function refreshNoteOutput() {
    const nt = noteText();
    const pre = $("#noteText"); if (pre) pre.textContent = nt.text;
    const b = pre && pre.parentNode.querySelector("b"); if (b) b.textContent = "まとめ文（" + nt.count + "試合）";
    const tw = $("#tweetText"); if (tw) tw.textContent = tweetText(LS.get("sy:note:url:" + DATA.slate) || "");
  }

  function bindNote() {
    const body = $("#noteBody");
    body.addEventListener("click", (e) => {
      const pb = e.target.closest("[data-pick]");
      if (pb) {
        const id = pb.closest(".pk").dataset.id, cur = LS.get(pickKey(id)) || {};
        if (cur.p === pb.dataset.pick) LS.del(pickKey(id)); else LS.set(pickKey(id), { p: pb.dataset.pick, c: cur.c || "" });
        const y = window.scrollY; renderNote(); window.scrollTo(0, y);
        return;
      }
      const b = e.target.closest("[data-act]"); if (!b) return;
      const act = b.dataset.act;
      if (act === "note-copy") copy(noteText().text);
      else if (act === "note-share") {
        const t = noteText().text;
        if (navigator.share) navigator.share({ text: t }).catch(() => {}); else copy(t);
      } else if (act === "tw-copy") copy(tweetText(LS.get("sy:note:url:" + DATA.slate) || ""));
      else if (act === "tw-open") window.open("https://x.com/intent/post?text=" + encodeURIComponent(tweetText(LS.get("sy:note:url:" + DATA.slate) || "")), "_blank");
    });
    const onEdit = (e) => {
      const t = e.target;
      if (t.dataset.cm) {
        const id = t.closest(".pk").dataset.id, cur = LS.get(pickKey(id)) || {};
        LS.set(pickKey(id), { p: cur.p, c: t.value }); refreshNoteOutput(); return;
      }
      if (t.dataset.set === "url") { LS.set("sy:note:url:" + DATA.slate, t.value.trim()); refreshNoteOutput(); return; }
      if (t.dataset.set || t.dataset.item) {
        const st = noteSettings();
        if (t.dataset.item) st.items[t.dataset.item] = t.checked; else st[t.dataset.set] = t.value;
        LS.set(NOTE_KEY, st);
        if (t.dataset.set === "hc") { const y = window.scrollY; renderNote(); window.scrollTo(0, y); } else refreshNoteOutput();
      }
    };
    body.addEventListener("input", onEdit);
    body.addEventListener("change", onEdit);
  }

  function copyText(m) {
    const cur = current(m), r = cur.r, favT = teamOf(m, m.fav), o = m.odds;
    const t = (x) => x.name_ja + (x.rank ? "(" + x.rank + "位" + (x.n ? "/" + x.n : "") + (x.pts != null ? "・勝点" + x.pts : "") + ")" : "");
    const fmt = (x) => x.rank ? x.name_ja + "：" + x.w + "勝" + x.d + "分" + x.l + "敗 得点" + x.gf + " 失点" + x.ga +
      (x.venue_rec ? "／" + (x === m.home ? "ホーム" : "アウェイ") + " " + x.venue_rec.w + "勝" + x.venue_rec.d + "分" + x.venue_rec.l + "敗 " + x.venue_rec.gf + "-" + x.venue_rec.ga : "") +
      (formText(x) ? "／直近5 " + formText(x) : "") +
      (x.rest != null ? "／中" + Math.max(0, x.rest - 1) + "日" + (x.prev_match ? "(前の試合 " + x.prev_match.date + " " + x.prev_match.comp + ")" : "") : "") +
      (x.next_gap != null ? "／次の試合 " + x.next_gap + "日後" + (x.next_match ? "(" + x.next_match.date + " " + x.next_match.comp + ")" : "") : "") : x.name_ja + "：データなし";
    const lines = [
      "【" + m.league_ja + " " + koLabel(m) + "】" + t(m.home) + " vs " + t(m.away),
      "・オッズ" + (o.pinnacle ? "(Pinnacle) " + o.pinnacle.h + " / " + o.pinnacle.d + " / " + o.pinnacle.a : "(平均) " + o.avg.h + " / " + o.avg.d + " / " + o.avg.a) + "（" + o.books + "社" + (o.updated ? "・" + o.updated + "時点" : "") + "）",
      "・市場の勝率 ホーム" + pct(m.prob.h) + " 引分" + pct(m.prob.d) + " アウェイ" + pct(m.prob.a),
      "・推定ハンデ " + favT.name_ja + "<" + m.line.est_label + ">" + (m.line.est !== m.line.fair ? "（オッズ上 " + m.line.fair_label + "）" : "（オッズから算出）") + (morningText(m) ? "　" + morningText(m) : ""),
    ];
    if (cur.actual) lines.push("・本ハンデ " + teamOf(m, cur.side).name_ja + "<" + JH.label(cur.k) + ">");
    lines.push("・判定 " + (r.side === "pass" ? "見送り" : SIDE_JA[r.side] + "★" + r.stars) + "（出し 全勝ち" + pct(r.dashi.full_win) + "・貰い" + pct(r.dashi.get) + "・勝ち換算" + sgn(r.dashi.win_equiv) + "）");
    lines.push("・予想スコア 本線" + m.scores.main.score + " / 対抗" + m.scores.alt.score);
    lines.push("・" + fmt(m.home), "・" + fmt(m.away));
    lines.push("・大勝チェック " + m.checklist.count + "/" + m.checklist.total + "：" + m.checklist.items.filter((i) => i.ok).map((i) => i.label.split("（")[0]).join("、"));
    if (m.back_ng.length) lines.push("・逆NG：" + m.back_ng.join("、"));
    if (m.flags.length) lines.push("・注意：" + m.flags.join("、"));
    if (m.referee) lines.push("・主審 " + m.referee);
    if (m.prev_minutes && m.prev_minutes.note) lines.push("・前の試合の出場時間（本命）" + m.prev_minutes.note);
    const ab = absText(m);
    if (ab.length) lines.push("・欠場・復帰（" + absSrc(m.absences) + "）", ...ab.map((x) => "　" + x));
    lines.push("", "この試合について、欠場・前節の主力の出場時間・ターンオーバー・カップ戦を含む過密日程・主審の傾向などを最新情報で調べて、上のハンデで出しとバックどちらが有利か深掘りしてください。過密日程・前節の主力の出場状況・ターンオーバーの見立ても予想に書いてください。");
    return lines.join("\n");
  }

  function copy(text) {
    const done = () => toast("コピーしました");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, () => fallback(text, done));
    } else fallback(text, done);
  }
  function fallback(text, done) {
    const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); done(); } catch (e) { toast("コピーできませんでした"); }
    ta.remove();
  }

  function filtered() {
    let ms = DATA.matches.slice();
    const act = activeLeagues();
    if (act) ms = ms.filter((m) => act.has(m.league));
    const withCur = ms.map((m) => ({ m: m, cur: current(m) }));
    let out = $("#onlyRec").checked ? withCur.filter((x) => x.cur.r.stars >= 3) : withCur;
    if ($("#sort").value === "star") {
      out.sort((a, b) => b.cur.r.stars - a.cur.r.stars || a.m.kickoff.localeCompare(b.m.kickoff));
    }
    return out.map((x) => x.m);
  }

  function renderChips() {
    const counts = {};
    DATA.matches.forEach((m) => { counts[m.league] = (counts[m.league] || 0) + 1; });
    const names = {};
    DATA.matches.forEach((m) => { names[m.league] = m.league_ja; });
    const ls = LEAGUE_ORDER.filter((l) => counts[l]);
    const act = activeLeagues();
    $("#chips").innerHTML = ['<button class="chip' + (!act ? " on" : "") + '" data-lg="ALL">すべて ' + DATA.matches.length + "</button>"]
      .concat(ls.map((l) => '<button class="chip' + (act && act.has(l) ? " on" : "") + '" data-lg="' + l + '">' + (act && act.has(l) ? "✓ " : "") + esc(names[l]) + " " + counts[l] + "</button>")).join("");
  }

  function renderList() {
    const ms = filtered();
    $("#list").innerHTML = ms.length ? ms.map(cardHTML).join("") :
      '<div class="empty">' + (DATA.matches.length ? "条件に合う試合はありません" : "この時間帯の対象試合はありません。<br>毎日6時・18時ごろに自動更新されます。") + "</div>";
  }

  function renderFav() {
    if (!DATA) { $("#favList").innerHTML = '<div class="empty">データがまだありません</div>'; $("#favHead").innerHTML = ""; return; }
    const ms = DATA.matches.filter((m) => isFav(m.id)).sort((a, b) => a.kickoff.localeCompare(b.kickoff));
    $("#favHead").innerHTML = ms.length ? '<div class="toolbar"><b>お気に入り ' + ms.length + "試合</b>" +
      '<button class="btn small" data-act="fav-clear" style="margin-left:auto">すべて外す</button></div>' : "";
    $("#favList").innerHTML = ms.length ? ms.map(cardHTML).join("") :
      '<div class="empty">お気に入りはまだありません。<br>予想タブの各試合の右上にある「♡」を押すと、ここに集まります。</div>';
  }

  function rerenderCard(id) {
    const m = DATA.matches.find((x) => x.id === id);
    if (!m) return;
    document.querySelectorAll('.card[data-id="' + CSS.escape(id) + '"]').forEach((el) => { el.outerHTML = cardHTML(m); });
  }

  function saveHH(m, k, side) {
    const r = evaluate(m, k, side, true);
    LS.set(hhKey(m.id), { k: k, side: side, rec: { side: r.side, stars: r.stars }, ts: Date.now(), slate: m.slate });
  }

  // ------------------------------------------------------------ ハンデ表の貼り付け
  function applyPaste() {
    const res = JH.parseTable($("#pasteText").value, DATA.matches);
    const done = res.results.map((r) => { saveHH(r.m, r.k, r.side); return teamOf(r.m, r.side).name_ja + "<" + JH.label(r.k) + ">"; });
    const got = new Set(res.results.map((r) => r.m.id));
    const missing = DATA.matches.filter((m) => !got.has(m.id) && !LS.get(hhKey(m.id))).map((m) => m.home.name_ja + "×" + m.away.name_ja);
    let msg = done.length + "試合に反映しました" + (done.length ? "：\n" + done.join("、") : "");
    if (res.ng.length) msg += "\n\n読めなかった行：\n" + res.ng.map((x) => "・" + x.line + "（" + x.why + "）").join("\n");
    if (missing.length) msg += "\n\n本ハンデが未入力の試合：\n" + missing.join("、");
    $("#pasteRes").textContent = msg;
    renderList();
  }

  // ------------------------------------------------------------ 振り返り
  function localEntry(rec) { return LS.get(hhKey(rec.id)); }

  function settleLocal(rec, e) {
    if (!rec.result || !e || !e.rec || e.rec.side === "pass") return null;
    const m = e.side === "h" ? rec.result.h - rec.result.a : rec.result.a - rec.result.h;
    const s = JH.settle(e.k, m);
    return e.rec.side === "back" ? -s : s;
  }

  function aggregate(rows) {
    const o = { n: 0, win: 0, lose: 0, push: 0, sum: 0 };
    rows.forEach((s) => { o.n++; o.sum += s; if (s > 1e-9) o.win++; else if (s < -1e-9) o.lose++; else o.push++; });
    return o;
  }
  function aggRow(name, a) {
    return "<tr><td>" + name + "</td><td>" + a.n + "</td><td>" + a.win + "</td><td>" + a.lose + "</td><td>" + a.push + "</td><td>" +
      (a.n ? pct(a.win / a.n) : "-") + '</td><td class="' + (a.sum >= 0 ? "win" : "lose") + '">' + (a.sum >= 0 ? "+" : "") + a.sum.toFixed(1) + "</td></tr>";
  }
  const TH = "<tr><th></th><th>件数</th><th>勝ち</th><th>負け</th><th>返金</th><th>貰い率</th><th>勝ち換算</th></tr>";

  function renderReview() {
    if (!HIST) { $("#reviewBody").innerHTML = '<div class="empty">記録がまだありません</div>'; return; }
    const lim = reviewDays ? new Date(Date.now() - reviewDays * 864e5).toISOString().slice(0, 10) : "0000";
    const recs = HIST.records.filter((r) => r.slate >= lim);
    const fin = recs.filter((r) => r.status === "final");
    const picks = fin.filter((r) => r.side !== "pass");
    const strong = picks.filter((r) => r.stars >= 3);
    const all = aggregate(strong.map((r) => r.settle));
    // 逆条件の検証（12/6〜。ホームの本命が対象）
    const withBc = picks.filter((r) => r.bc != null && r.settle_dashi != null);
    const bcRows = withBc.length ? [
      ["ホーム本命・逆条件0個（出し）", withBc.filter((r) => r.fav === "h" && r.bc === 0).map((r) => r.settle_dashi)],
      ["ホーム本命・逆条件1個（逆）", withBc.filter((r) => r.fav === "h" && r.bc === 1).map((r) => -r.settle_dashi)],
      ["ホーム本命・逆条件2個以上（逆）", withBc.filter((r) => r.fav === "h" && r.bc >= 2).map((r) => -r.settle_dashi)],
      ["アウェイ本命（出し）", withBc.filter((r) => r.fav === "a").map((r) => r.settle_dashi)],
    ].filter((x) => x[1].length).map((x) => aggRow(x[0], aggregate(x[1]))).join("") : "";
    const byStar = [5, 4, 3, 2, 1].map((s) => aggRow("★" + s, aggregate(picks.filter((r) => r.stars === s).map((r) => r.settle)))).join("") +
      aggRow("★3以上", all) + aggRow("全試合", aggregate(picks.map((r) => r.settle)));
    const lgs = LEAGUE_ORDER.filter((l) => picks.some((r) => r.league === l));
    const byLg = lgs.map((l) => aggRow(esc((picks.find((r) => r.league === l) || {}).league_ja || l), aggregate(picks.filter((r) => r.league === l).map((r) => r.settle)))).join("");
    const bySide = ["dashi", "back"].filter((s) => picks.some((r) => r.side === s)).map((s) => aggRow(SIDE_JA[s], aggregate(picks.filter((r) => r.side === s).map((r) => r.settle)))).join("");
    const loc = fin.map((r) => settleLocal(r, localEntry(r))).filter((x) => x != null);
    const la = aggregate(loc);
    const byDay = {};
    recs.filter((r) => reviewAll || r.side !== "pass" || localEntry(r)).forEach((r) => { (byDay[r.slate] = byDay[r.slate] || []).push(r); });
    const W = "日月火水木金土";
    const dayHTML = Object.keys(byDay).sort().reverse().map((d) => {
      const dt = new Date(d + "T00:00:00+09:00");
      return '<div class="day">' + (dt.getMonth() + 1) + "/" + dt.getDate() + "(" + W[dt.getDay()] + ")</div>" + byDay[d].sort((a, b) => a.kickoff.localeCompare(b.kickoff)).map(recHTML).join("");
    }).join("");
    $("#reviewBody").innerHTML =
      '<div class="chips">' + [[7, "直近7日"], [30, "直近30日"], [0, "全期間"]].map((x) => '<button class="chip' + (reviewDays === x[0] ? " on" : "") + '" data-days="' + x[0] + '">' + x[1] + "</button>").join("") + "</div>" +
      '<div class="sum"><div class="box"><div class="t">★3以上</div><div class="v">' + all.n + '<small>件</small></div></div>' +
      '<div class="box"><div class="t">貰い率</div><div class="v">' + (all.n ? pct(all.win / all.n) : "-") + '</div></div>' +
      '<div class="box"><div class="t">勝ち換算</div><div class="v ' + (all.sum >= 0 ? "win" : "lose") + '">' + (all.sum >= 0 ? "+" : "") + all.sum.toFixed(1) + "</div></div></div>" +
      '<div class="desc">推定ハンデで、締切前の最後の予想（18時更新）の判定（出し/バック）どおりにした場合の成績。勝ち換算は全勝ち=+1、4割勝ち=+0.4…の合計（手数料なし）。※12/5より前は「見送り」があった時期の記録です。</div>' +
      (picks.length ? '<table class="tb">' + TH + byStar + "</table>" + (bySide ? '<table class="tb">' + TH + bySide + "</table>" : "") + '<table class="tb">' + TH + byLg + "</table>" : "") +
      '<div class="sec-t">逆条件の検証（12/6〜・推定ハンデ）</div>' +
      (bcRows ? '<table class="tb">' + TH + bcRows + "</table>" : '<div class="desc">12/6以降の試合の結果が出ると、逆条件の個数ごとの成績がここに出ます（振り返り時点：1個以上で逆37勝17敗、2個以上で逆14勝3敗）。</div>') +
      '<div class="sec-t">本ハンデを入力した試合（この端末の記録）</div>' +
      (la.n ? '<table class="tb">' + TH + aggRow("本ハンデ", la) + "</table>" : '<div class="desc">予想タブで本ハンデを入れると、ここに実際のハンデでの成績が出ます。</div>') +
      '<div class="toolbar"><label><input type="checkbox" id="reviewAll"' + (reviewAll ? " checked" : "") + '> 12/5より前の「見送り」も表示</label></div>' +
      (dayHTML || '<div class="empty">まだ記録はありません</div>');
  }

  function recHTML(r) {
    const hc = '<span class="hc">&lt;' + JH.label(r.k_est) + "&gt;</span>";
    const line = esc(r.home) + (r.fav === "h" ? hc : "") + '<span class="muted"> × </span>' + esc(r.away) + (r.fav === "a" ? hc : "");
    const tag = r.side === "pass" ? '<span class="muted">見送り</span>' : SIDE_JA[r.side] + " " + "★" + r.stars;
    let right = '<span class="muted">' + (r.status === "pending" ? "結果待ち" : r.status === "void" ? "中止/延期" : r.status === "unknown" ? "結果不明" : "") + "</span>";
    if (r.status === "final") {
      const s = r.side === "pass" ? r.settle_dashi : r.settle;
      const cls = r.side === "pass" ? "muted" : s > 1e-9 ? "win" : s < -1e-9 ? "lose" : "push";
      right = r.result.h + "-" + r.result.a + (r.et ? '<span class="muted">(延長前)</span>' : "") + '<br><span class="' + cls + '">' + (r.side === "pass" ? "出しなら" : "") + JH.settleText(s) + "</span>";
    }
    const e = localEntry(r);
    let loc = "";
    if (e && e.k != null) {
      const ls = settleLocal(r, e);
      loc = '<br><span class="muted">本ハンデ ' + (e.side === "h" ? esc(r.home) : esc(r.away)) + "&lt;" + JH.label(e.k) + "&gt; " + (e.rec ? (SIDE_JA[e.rec.side] + (e.rec.side !== "pass" ? "★" + e.rec.stars : "")) : "") + (ls != null ? " → " + JH.settleText(ls) : "") + "</span>";
    }
    return '<div class="rrow"><div class="l"><span class="muted">' + esc(r.league_ja) + "</span> " + line + "<br>" + tag + loc + '</div><div class="r">' + right + "</div></div>";
  }

  // ------------------------------------------------------------ 使い方
  function renderGuide() {
    const st = DATA ? DATA.settings : { strict_bump: 0, payout: 1.9, back_heavy: 4 };
    const s = DATA ? DATA.status : {};
    let html =
      '<label class="swset"><input type="checkbox" id="swipeSet"' + (swipeOn() ? " checked" : "") + "> 画面を大きく左右にスワイプしてタブを切り替える</label>" +
      "<h3>更新のタイミング</h3><p>毎日 <b>6時ごろ</b> と <b>18時ごろ</b> に自動更新。その日の昼12時〜翌日昼12時にキックオフする試合（プレミア・ラ・リーガ・セリエA・ブンデス・リーグアン・CL・EL）が対象です。18時の更新が締切前の最新オッズです。</p>" +
      "<h3>推定ハンデ</h3><p>その時点のブックメーカーのオッズ（Pinnacle優先）から得点差の確率を出し、出しとバックがちょうど五分になるラインを推定ハンデとしています" + (st.strict_bump ? "（そこに <b>" + st.strict_bump + "分</b> 上乗せ）" : "（上乗せなし）") + "。18時の更新が締切に一番近いオッズです。</p>" +
      "<h3>判定（出し/バック）と★</h3><p>推定ハンデでは必ず「出し」か「バック」のどちらかに決めます（条件付きの判定はなし）。本ハンデを入れたときだけ、下の条件で「見送り」になることがあります。★はその判定の自信度です。11/17〜12/4の154試合の振り返りから決めた条件で判定し、各試合の理由の1行目に<b>逆条件に何個当てはまるか</b>を書きます。</p><p><b>逆（バック）条件</b>（ホームの本命だけが対象）</p><ul><li>①ラインが1〜1.9、または2以上（1半〜1半9は単独では数えず、他の条件と重なれば数える）</li><li>②本命が中2日以内（前の試合で主力を休ませていた本命は、疲労の条件なので数えない。プレミアのクラブは6時・18時の更新で公式ファンタジー（FPL）の出場時間から自動判定。それ以外は判定できないのでそのまま数える）</li><li>③本命が中3日以内に欧州戦（CL・EL・ECL）を控える</li><li>④国内カップ戦</li></ul><p>「公正より重い」は逆条件に数えません（差は最新オッズで取り直しても残ったときだけ根拠にするため）。</p><p>1個以上でバック（振り返りでは逆37勝17敗）。2個以上は逆★3、推定ラインでも逆の期待値がプラスなら★4（2個以上で逆14勝3敗）。1個は逆★2、期待値+3%以上なら★3。</p><p><b>それ以外は出し</b>。★は次の材料で決めます。</p><ul><li>出し寄り：逆条件0個のホームの本命（出し24勝16敗）、リーグ戦で本命が中3日以上かつ休養が格下以上（出し64%）、代表明けで国内戦の本命（出し61%）、欧州カップ戦（CL・EL）のアウェイの本命で本ハンデが公正より2段以上重い（出し6勝2敗。リーグ戦には使わない）、そのラインでの出しの勝ち換算、大勝チェック、出しの貰い確率、1点差勝ちで全勝ちのライン（0/6・0/9など）</li><li>★を下げる材料：格下にも力がある、本命の不調、格下の好調、EL・カップ戦（★4まで）、データが少ない（★3まで）</li></ul><p><b>本ハンデを入れたときの追加ルール</b>（1段＝ラインの1目盛り。0/5→0/6で1段）</p><ul><li><b>見送り</b>：逆条件0個のホームの本命でも、本ハンデが公正より2段以上重く、休養でも格下より有利でない（中○日が格下より多くない）ときは出しにせず見送り（12/12から。ホームの本命・ライン1未満で2段以上重い試合は出し2勝6敗、勝った2試合は本命が休養で有利だった）</li><li>公正との差を根拠にした★は2まで（差だけで★3以上にしない）</li><li>本ハンデと公正の差が3段以上なら理由の先頭に注意を出します：決める前に最新オッズ（取引所を含む複数社）で公正を取り直し、欠場・監督のニュースを確認</li></ul><p>退場は試合前に読めないので判定に入れません。条件は結果を見てから組んだものなので、振り返りタブの「逆条件の検証」で今後の成績を確かめ続けます。</p>" +
      "<h3>欠場・出場停止・復帰（プレミアのみ）</h3><p>プレミアのクラブが出る試合（CL・EL・国内カップも含む）は、6時・18時の自動更新のたびにプレミア公式ファンタジー（FPL）の無料データを取り込み、予想タブの各試合の「データ・欠場・大勝チェック」を開くと次の順で表示します。本命が中2日以内で前の試合がプレミアなら、その試合で主力が何分出たかも一緒に表示します。プレミア以外のリーグは無料で取れる欠場データがないため表示しません。</p><ul><li><b>停止</b>：出場停止（その大会のみ）</li><li><b>欠場</b>：負傷など。理由・復帰見込み・何試合続けて欠場しているか</li><li><b>微妙</b>：出場微妙（出場確率）</li><li><b>復帰</b>：前の試合まで欠場していて、今回は出られる見込みの選手</li><li><b>長期離脱（織り込み済み）</b>：今季一度も出ていない、またはチームの試合の半分以上（最低4試合）続けて欠場している選手。その状態で戦い続けているのが今のチーム力なので、小さく分けて表示します</li></ul><p>上の色付きの札で「主力欠場2人（FW1・MF1）」のように、主力が何人・どのポジションでいないかをまとめます。発表済みの欠場はオッズ（＝推定ハンデ）に織り込まれているので、★の計算には入れていません。</p>" +

      "<h3>アプリとして使う（iPhone）</h3><p>Safariでこのページを開き、共有ボタン →「ホーム画面に追加」。以後はアイコンから全画面で開けます。収支の記録はアプリの中に保存されるので、記録は必ずアイコンから開いて行ってください（Safariで開いたページとは保存場所が別です）。アイコンを削除すると記録も消えるので、収支タブの「ファイルに保存」でときどきバックアップを取ってください。</p>" +
      "<h3>収支の記録</h3><p>予想タブの各試合の「🧾 買った」から、ハンデ・出しの側・買い目（出し側/バック側）・金額を記録（金額は万円単位：1なら¥10,000、3なら¥30,000）。結果が出ると自動で精算します（勝ちは10%控除、一部勝ち・一部負け込み）。結果は朝6時・18時の更新に加えて、毎朝7:15ごろに「結果だけ更新」で反映されます（早朝キックオフの試合も含めて、ほぼすべてこの時点で反映）。結果が出ない試合は収支タブで手入力もできます。今週・前週・前々週（1週間＝日曜の夜〜翌週日曜の朝）と累計の収支・回収率、週ごとの表、日ごとの記録、累計の推移グラフを表示します。</p>" +
      "<h3>まとめ（note用）</h3><p>まとめタブで、載せたい試合に「出し・バック・見送り」をタップ。チェックした試合だけが、リーグ別・キックオフ順の見やすい文章になります。「まとめてコピー」でnoteに貼り付け、「▼▼▼ ここから有料 ▼▼▼」の位置に有料ラインを引いてください。前書き・後書き・載せる項目・有料ラインの位置は「まとめ文の設定」で変えられます（保存されます）。公開後はnoteのURLを入れて「Xの投稿画面を開く」で告知できます（API不要・無料）。</p>" +
      "<h3>ハンデ表</h3><p>ハンデ表タブに、その回の全試合を【リーグ】ごとに「ホーム／(試合時間)／アウェイ」の3行で、試合ごとに1行あけて並べます（ハンデは出し側のチーム名の後ろに&lt;0/3&gt;の形）。一番上の「締切時間：」は欄に入れた時間が入ります。「まとめてコピー」でそのまま貼り付けられます。上の切り替えで推定ハンデ／本ハンデを選べます。</p>" +
      "<h3>リーグの絞り込み</h3><p>予想タブ上のリーグのボタンは複数選べます（例：ラ・リーガとプレミアを押すとその2つだけ表示）。もう一度押すと外れ、「すべて」で全リーグに戻ります。選んだ組み合わせは次に開いたときも残ります（その日に試合がないリーグは自動で無視）。</p>" +
      "<h3>お気に入り</h3><p>予想タブの各試合の右上にある「♡」を押すと「♥」になり、お気に入りタブにその試合だけが集まります。お気に入りタブでも本ハンデの入力や「買った」の記録ができます。もう一度押すと外れます。</p>" +
      "<h3>本ハンデの入れ方</h3><p>各カードの入力欄に「0半6」「0/5」「1.2」「1半7」のように入れて「計算」。入れると、そのラインで判定（出し/バック）と★を計算し直し、右上の札に「本」が付きます。推定ハンデのときから「出し★2 → バック★4に変わりました」「★2→★3に上がりました」のように、どう変わったかも表示します（ラインが1〜1.9・2以上に入ると逆条件①が加わる、逆条件0個のホームの本命で本ハンデが公正より2段以上重く休養でも有利でないと見送りになる、など）。ハンデ表をまとめて貼る場合は「ハンデ表を貼り付け」へ。入れたハンデはこの端末に保存され、振り返りタブで本ハンデでの成績も出ます。</p>" +
      "<h3>期待値について</h3><p>カード内の「期待値」は、勝ち分から10%控除（払戻 <b>" + st.payout + "倍</b>、4割勝ちなら+0.36）として計算しています（★評価には使っていません）。</p>" +
      "<h3>データの取得状況（今回の更新）</h3><p>オッズ：" + esc(s.odds || "-") + (s.odds_remaining ? "（今月の残り " + esc(s.odds_remaining) + " クレジット）" : "") + "<br>順位・日程：" + esc(s.football_data || "-") + "<br>カップ戦・ELの日程（休養日数用）：" + esc(s.espn || "-") + (s.espn_other ? "<br>CL・ELの5大リーグ以外のクラブの国内日程：" + esc(s.espn_other) : "") + (s.espn_form ? "<br>直近5試合（全大会）：" + esc(s.espn_form) : "") + "<br>欠場情報：" + esc(s.injuries || "-") + "<br>AI調査：" + esc(s.ai || "-") + "</p>" +
      "<h3>注意</h3><p>個人のミス・退場など予測できない出来事は織り込めません。欠場やターンオーバーはオッズに反映されますが、細かい情報はカードの「コピー」からClaudeに深掘りを頼むと確実です。</p>";
    if (MEMBERS) {
      html = html.replace(/<h3>まとめ（note用）<\/h3>[\s\S]*?(?=<h3>)/, "").replace(/<h3>データの取得状況（今回の更新）<\/h3>[\s\S]*?(?=<h3>)/, "")
        .replace("振り返りタブの「逆条件の検証」で今後の成績を確かめ続けます", "今後の成績で確かめ続けます");
    }
    $("#guideBody").innerHTML = html;
    const sw = $("#swipeSet");
    if (sw) sw.addEventListener("change", () => { LS.set("sy:swipe", sw.checked); toast(sw.checked ? "スワイプで切り替えます" : "スワイプでの切り替えをオフにしました"); });
  }

  // ------------------------------------------------------------ 起動
  function renderMeta() {
    $("#slate").textContent = DATA.slate_label;
    const h = new Date(DATA.generated_at).getHours();
    $("#meta").textContent = "更新 " + DATA.generated_jst + "・次回 " + (h < 12 ? "18時ごろ" : "翌朝6時ごろ");
    const s = DATA.status, warn = [];
    if (s.odds && s.odds.indexOf("エラー") >= 0) warn.push("オッズの取得でエラーが出ています（" + s.odds + "）");
    if (s.football_data && s.football_data.indexOf("エラー") >= 0) warn.push("順位・日程データの取得でエラーが出ています（" + s.football_data + "）");
    if (s.football_data === "未取得") warn.push("FOOTBALL_DATA_KEY が未設定のため、順位・戦績・主審が出ていません");
    if (!DATA.matches.length && s.warnings && s.warnings.length) warn.push("取得エラー：" + s.warnings.slice(0, 3).join(" / "));
    $("#notice").innerHTML = warn.map((w) => '<div class="notice">' + esc(w) + "</div>").join("");
  }

  // ------------------------------------------------------------ 大きな横スワイプでタブ切り替え
  function swipeOn() { return LS.get("sy:swipe") !== false; }
  function scrollableX(el) {
    for (; el && el !== document.body; el = el.parentElement) {
      const cs = getComputedStyle(el);
      if ((cs.overflowX === "auto" || cs.overflowX === "scroll") && el.scrollWidth > el.clientWidth + 2) return true;
    }
    return false;
  }
  function bindSwipe() {
    let sx = 0, sy = 0, st = 0, ok = false;
    const EDGE = 24; // 画面の端は iPhone の操作（戻る等）と重なるので使わない
    document.addEventListener("touchstart", (e) => {
      ok = false;
      if (!swipeOn() || e.touches.length !== 1) return;
      const t = e.touches[0];
      sx = t.clientX; sy = t.clientY; st = Date.now();
      if (sx < EDGE || sx > window.innerWidth - EDGE) return;
      if (e.target.closest && e.target.closest("input, textarea, select, canvas, nav.tabs")) return;
      if (scrollableX(e.target)) return; // 横に動かせる表やリーグの並びの上では切り替えない
      ok = true;
    }, { passive: true });
    document.addEventListener("touchend", (e) => {
      if (!ok) return;
      ok = false;
      const t = e.changedTouches[0];
      const dx = t.clientX - sx, dy = t.clientY - sy;
      const need = Math.min(150, window.innerWidth * 0.35); // 大きく動かしたときだけ
      if (Math.abs(dx) < need || Math.abs(dx) < Math.abs(dy) * 2 || Date.now() - st > 900) return;
      if (window.getSelection && String(window.getSelection()).length) return;
      const tabs = Array.from(document.querySelectorAll("nav.tabs button"));
      const cur = tabs.findIndex((b) => b.classList.contains("on"));
      const next = cur + (dx < 0 ? 1 : -1);
      if (cur < 0 || next < 0 || next >= tabs.length) return;
      tabs[next].click();
      const nav = document.querySelector("nav.tabs");
      nav.scrollLeft = tabs[next].offsetLeft - (nav.clientWidth - tabs[next].offsetWidth) / 2;
      const p = document.getElementById(tabs[next].dataset.tab);
      if (p) { p.classList.remove("swipe-l", "swipe-r"); void p.offsetWidth; p.classList.add(dx < 0 ? "swipe-l" : "swipe-r"); }
    }, { passive: true });
  }

  function bind() {
    bindSwipe();
    document.querySelectorAll("nav.tabs button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("nav.tabs button").forEach((x) => x.classList.toggle("on", x === b));
      document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("on", p.id === b.dataset.tab));
      if (b.dataset.tab === "review") renderReview();
      if (b.dataset.tab === "money") renderMoney();
      if (b.dataset.tab === "fav") renderFav();
      if (b.dataset.tab === "note") renderNote();
      if (b.dataset.tab === "htable") renderHTable();
      window.scrollTo(0, 0);
    }));
    $("#chips").addEventListener("click", (e) => {
      const c = e.target.closest(".chip"); if (!c) return;
      const l = c.dataset.lg;
      if (l === "ALL") selLeagues = new Set();
      else {
        // 今日の試合にないリーグの保存分は外してから切り替える
        const act = activeLeagues();
        selLeagues = act ? new Set(act) : new Set();
        if (selLeagues.has(l)) selLeagues.delete(l); else selLeagues.add(l);
      }
      LS.set("sy:leagues", [...selLeagues]);
      renderChips(); renderList();
    });
    $("#onlyRec").addEventListener("change", renderList);
    $("#sort").addEventListener("change", renderList);
    $("#pasteBtn").addEventListener("click", () => $("#paste").classList.toggle("on"));
    $("#pasteApply").addEventListener("click", applyPaste);
    $("#pasteClear").addEventListener("click", () => {
      DATA.matches.forEach((m) => LS.del(hhKey(m.id)));
      $("#pasteRes").textContent = "本ハンデを消しました"; renderList();
    });
    $("#reviewBody").addEventListener("click", (e) => { const c = e.target.closest(".chip"); if (!c) return; reviewDays = +c.dataset.days; renderReview(); });
    $("#reviewBody").addEventListener("change", (e) => { if (e.target.id === "reviewAll") { reviewAll = e.target.checked; renderReview(); } });
    const doCalc = (card) => {
      const m = DATA.matches.find((x) => x.id === card.dataset.id);
      const inp = card.querySelector('[data-act="hh"]'), sel = card.querySelector('[data-act="side"]');
      const k = JH.parse(inp.value);
      if (k == null) { if (inp.value.trim()) toast("ハンデが読めません（例: 0半6, 0/5, 1.2）"); return; }
      saveHH(m, k, sel.value); rerenderCard(m.id);
    };
    const onClick = (e) => {
      const b = e.target.closest("[data-act]"); if (!b) return;
      if (b.dataset.act === "fav-clear") {
        if (!confirm("お気に入りをすべて外しますか？")) return;
        DATA.matches.forEach((x) => LS.del(favKey(x.id))); renderFav(); renderList(); return;
      }
      const card = b.closest(".card"); if (!card) return;
      const m = DATA.matches.find((x) => x.id === card.dataset.id);
      if (b.dataset.act === "fav") {
        if (isFav(m.id)) LS.del(favKey(m.id)); else LS.set(favKey(m.id), 1);
        rerenderCard(m.id);
        if ($("#fav").classList.contains("on")) renderFav();
        toast(isFav(m.id) ? "お気に入りに追加しました" : "お気に入りから外しました");
      }
      else if (b.dataset.act === "calc") doCalc(card);
      else if (b.dataset.act === "clear") { LS.del(hhKey(m.id)); rerenderCard(m.id); }
      else if (b.dataset.act === "copy") copy(copyText(m));
      else if (b.dataset.act === "bet-open") { openBet.add(m.id); rerenderCard(m.id); }
      else if (b.dataset.act === "bet-cancel") { openBet.delete(m.id); rerenderCard(m.id); }
      else if (b.dataset.act === "bet-unit") { card.querySelector('[data-f="stake"]').value = b.dataset.n; }
      else if (b.dataset.act === "bet-save") { if (saveBetFromCard(card, m)) { openBet.delete(m.id); rerenderCard(m.id); } }
      else if (b.dataset.act === "bet-del") {
        if (!confirm("この試合の購入記録を取り消しますか？")) return;
        const bets = loadBets(); delete bets[m.id]; saveBets(bets); openBet.delete(m.id); rerenderCard(m.id);
      }
    };
    const onKey = (e) => { if (e.key === "Enter" && e.target.dataset.act === "hh") { e.preventDefault(); doCalc(e.target.closest(".card")); } };
    const onChange = (e) => {
      if (e.target.dataset.act === "side") { const card = e.target.closest(".card"); if (card.querySelector('[data-act="hh"]').value.trim()) doCalc(card); }
    };
    ["#list", "#fav"].forEach((sel) => {
      const el = $(sel);
      el.addEventListener("click", onClick); el.addEventListener("keydown", onKey); el.addEventListener("change", onChange);
    });
  }

  const EURO = { CL: 1, EL: 1, ECL: 1 };
  // 試合時間は「日本時間（現地 ○:○○）」で表示
  const LEAGUE_TZ = { PL: "Europe/London", FAC: "Europe/London", EFLC: "Europe/London", PD: "Europe/Madrid", CDR: "Europe/Madrid",
    SA: "Europe/Rome", CI: "Europe/Rome", BL1: "Europe/Berlin", DFB: "Europe/Berlin", FL1: "Europe/Paris" };
  function localTime(m) {
    if (m.kickoff_local) return m.kickoff_local;
    const tz = m.tz || LEAGUE_TZ[m.league];
    if (!tz) return "";
    try {
      const d = new Date(m.kickoff);
      const f = (opt, z) => new Intl.DateTimeFormat("ja-JP", Object.assign({ timeZone: z }, opt)).format(d);
      const hm = f({ hour: "2-digit", minute: "2-digit", hourCycle: "h23" }, tz);
      const md = (z) => f({ month: "numeric", day: "numeric" }, z);
      return md(tz) === md("Asia/Tokyo") ? hm : md(tz).replace("月", "/").replace("日", "") + " " + hm;
    } catch (e) { return ""; }
  }
  function koHTML(m) {
    const lt = localTime(m);
    return esc(m.kickoff_jst) + (lt ? '<span class="lt">（現地 ' + esc(lt) + "）</span>" : "");
  }
  function koLabel(m) {
    const lt = localTime(m);
    return m.kickoff_jst + (lt ? "（現地 " + lt + "）" : "");
  }
  function fillCtx(m) {
    const c = m.ctx;
    if (c.fav_home !== undefined) return;
    const ft = m.fav === "h" ? m.home : m.away, dt = m.fav === "h" ? m.away : m.home;
    const nc = (ft.next_match || {}).comp;
    Object.assign(c, { fav_home: m.fav === "h", fav_rest: ft.rest != null ? ft.rest : null, dog_rest: dt.rest != null ? dt.rest : null,
      k_fair: m.line.fair, fav_euro_gap: EURO[nc] ? ft.next_gap : null, fav_euro_comp: EURO[nc] ? nc : null });
  }
  function load() {
    const t = "?t=" + Date.now();
    Promise.all([
      fetch(BASE + "data/latest.json" + t).then((r) => r.json()),
      fetch(BASE + "data/history.json" + t).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]).then(([d, h]) => {
      DATA = d; HIST = h;
      DATA.matches.forEach(fillCtx);
      selLeagues = new Set(LS.get("sy:leagues") || []);
      HIST_BY_ID = {};
      ((h && h.records) || []).forEach((r) => { HIST_BY_ID[r.id] = r; });
      renderMeta(); renderChips(); renderList(); renderGuide();
    }).catch(() => {
      $("#meta").textContent = "データがまだありません（初回の自動更新を待つか、Actions から手動で実行してください）";
      renderGuide();
    });
  }
  bind();
  bindMoney();
  bindNote();
  bindHTable();
  load();
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }
})();
