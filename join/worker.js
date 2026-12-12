// 1週間サブスクパスの登録フォーム（Cloudflare の yosou-join。ログインなしで開ける）。
// note の有料部分の登録リンク（…/?p=合言葉）を開いてメールアドレスを入れると、soccer-review の
// 「会員の登録（フォーム）」を起動し、登録が反映されたら会員版（yosou-book）へ進む（1〜2分）。
// 必要なもの：Worker のシークレット GH_TOKEN（soccer-review の Actions 読み書き・Contents 読み取り）

const REVIEW = "ochihiro1026-dev/soccer-review";
const MEMBERS_URL = "https://yosou-book.yosou-book.workers.dev/";
const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const js = (v) => JSON.stringify(v).replace(/</g, "\\u003c");

const gh = (env, path, init = {}) =>
  fetch(`https://api.github.com/repos/${REVIEW}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "yosou-join",
      ...(init.headers || {}),
    },
  });

const normCode = (s) => String(s || "").toUpperCase().replace(/[^0-9A-Z]/g, "");
const todayJST = () => new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const CSS = `
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif;background:#f3f4f2;color:#1b1f1d;line-height:1.7}
header{background:#13201b;color:#fff;padding:22px 18px 18px}header h1{margin:0;font-size:1.3rem}header p{margin:4px 0 0;color:#b9c7c0;font-size:.9rem}
main{max-width:520px;margin:0 auto;padding:18px}
.card{background:#fff;border-radius:16px;padding:18px;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-bottom:14px}
label{display:block;font-weight:700;margin:12px 0 6px}input[type=email],input[type=text]{width:100%;font-size:1.05rem;padding:12px;border:1px solid #cfd6d2;border-radius:10px;background:#fff}
.chk{display:flex;gap:10px;align-items:flex-start;font-size:.92rem;margin-top:14px}.chk input{width:22px;height:22px;margin-top:2px;flex:none}
button,.btn{display:block;width:100%;margin-top:18px;padding:14px;font-size:1.05rem;font-weight:700;border:0;border-radius:12px;background:#2f7a6a;color:#fff;text-align:center;text-decoration:none}
.note{font-size:.88rem;color:#55605a}.ok{color:#2f7a6a}.ng{color:#a8551f}ol{padding-left:1.3em;margin:6px 0}`;

const page = (title, body) =>
  new Response(
    `<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>${esc(title)}｜サッカー予想ブック</title><style>${CSS}</style></head>
<body><header><h1>⚽ サッカー予想ブック</h1><p>1週間サブスクパスの登録</p></header><main>${body}</main></body></html>`,
    { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex" } },
  );

const form = (msg = "", email = "", code = "") =>
  page(
    "登録",
    `${msg ? `<div class="card ng">${msg}</div>` : ""}
<div class="card"><form method="post" action="/">
<label for="email">メールアドレス</label>
<input id="email" name="email" type="email" autocomplete="email" inputmode="email" required value="${esc(email)}" placeholder="例）name@example.com">
<p class="note">ログインのたびに、このアドレスへコードが届きます。受け取れるアドレスを入れてください。</p>
${code
  ? `<input type="hidden" name="code" value="${esc(code)}">`
  : `<label for="code">合言葉</label>
<input id="code" name="code" type="text" autocapitalize="characters" autocomplete="off" required placeholder="例）ABCD-1234">
<p class="note">note の「1週間サブスクパス」の有料部分に書いてあります。</p>`}
<label class="chk"><input type="checkbox" name="agree" value="1" required><span>20歳以上です。予想は試合の分析情報で、結果を保証するものではないことを了承します。ログインは購入した本人だけが使います。</span></label>
<button type="submit">登録する</button>
</form></div>
<div class="card note">登録した日から1週間見られます（例：12/15(火)に登録 → 12/22(火) 23:59まで）。見られる間に次のパスで登録すると、さらに1週間延びます。</div>`,
  );

const done = (email, code) =>
  page(
    "登録しています",
    `<div class="card"><h2 id="t" style="margin-top:0">登録しています…</h2>
<p id="m">そのまま1〜2分お待ちください。登録できたら、会員ページへ進みます。</p>
<a class="btn" id="go" href="${MEMBERS_URL}" style="display:none">会員ページへ進む</a>
<p class="note">会員ページでは、登録したメールアドレス（${esc(email)}）を入れて、メールで届いたコードを入れるとログインできます。iPhone は共有ボタン →「ホーム画面に追加」でアプリのように使えます。</p></div>
<script>
(function(){var n=0,b={email:${js(email)},code:${js(code)}};
function fin(ok,until){var t=document.getElementById("t"),m=document.getElementById("m"),g=document.getElementById("go");g.style.display="block";
if(ok){t.textContent="登録できました";t.className="ok";m.textContent=until+" まで見られます。会員ページへ進みます…";setTimeout(function(){location.href=${js(MEMBERS_URL)}},2500);}
else{t.textContent="もう少しかかっています";m.textContent="数分後に下のボタンから会員ページを開いてください。入れないときは問い合わせ先へご連絡ください。";}}
function poll(){n++;fetch("/status",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify(b)}).then(function(r){return r.json()}).then(function(j){if(j.ok)fin(true,j.until);else if(n<36)setTimeout(poll,5000);else fin(false)}).catch(function(){if(n<36)setTimeout(poll,5000);else fin(false)});}
setTimeout(poll,8000);})();
</script>`,
  );

async function readJSON(env, path) {
  const r = await gh(env, `/contents/${path}?ref=main`, { headers: { Accept: "application/vnd.github.raw+json" } });
  if (!r.ok) throw new Error(`${path} ${r.status}`);
  return r.json();
}

async function validCode(env, code, anyWeek = false) {
  const pass = await readJSON(env, "members/pass.json");
  const t = todayJST();
  return (pass.codes || []).some((c) => normCode(c.code) === code && (anyWeek || (c.from <= t && t <= c.to)));
}

// 登録が反映されたか（メールアドレスと合言葉の両方が必要。合言葉を知らない人は会員かどうかを調べられない）
async function status(request, env) {
  const json = (o) => new Response(JSON.stringify(o), { headers: { "content-type": "application/json", "cache-control": "no-store" } });
  let b = {};
  try { b = await request.json(); } catch { return json({ ok: false }); }
  const email = String(b.email || "").trim().toLowerCase();
  const code = normCode(b.code);
  if (!env.GH_TOKEN || !EMAIL_RE.test(email) || code.length < 4) return json({ ok: false });
  try {
    if (!(await validCode(env, code, true))) return json({ ok: false });
    const d = await readJSON(env, "members/members.json");
    const t = todayJST();
    const m = (d.members || []).find((x) => String(x.email || "").toLowerCase() === email);
    if (m && m.until && m.until >= t) {
      const [y, mo, da] = m.until.split("-").map(Number);
      const wd = "日月火水木金土"[new Date(Date.UTC(y, mo - 1, da)).getUTCDay()];
      return json({ ok: true, until: `${mo}/${da}(${wd}) 23:59` });
    }
  } catch (e) {
    console.log("status:", String(e));
  }
  return json({ ok: false });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/status" && request.method === "POST") return status(request, env);
    if (url.pathname !== "/") return new Response("Not found", { status: 404 });
    if (request.method === "GET") {
      const p = normCode(url.searchParams.get("p"));
      return form("", "", p.length >= 4 ? p : "");
    }
    if (request.method !== "POST") return new Response("Method not allowed", { status: 405 });

    const f = await request.formData();
    const email = String(f.get("email") || "").trim().toLowerCase();
    const code = normCode(f.get("code"));
    const keep = code.length >= 4 ? code : "";
    if (!EMAIL_RE.test(email) || email.length > 200) return form("メールアドレスの形が正しくありません。", email, keep);
    if (!f.get("agree")) return form("確認事項にチェックを入れてください。", email, keep);
    if (code.length < 4) return form("合言葉を入れてください。", email);
    if (!env.GH_TOKEN) return form("ただいま登録を受け付けられません。時間をおいてお試しください。", email, keep);

    try {
      if (!(await validCode(env, code))) return form("このリンク（合言葉）は使えないか、使える期間が過ぎています。note の購入ページをもう一度確かめてください。", email);
      const r = await gh(env, "/actions/workflows/join.yml/dispatches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ref: "main", inputs: { email, code } }),
      });
      if (r.status !== 204) throw new Error(`dispatch ${r.status} ${(await r.text()).slice(0, 200)}`);
    } catch (e) {
      console.log("登録できず:", String(e));
      return form("ただいま混み合っています。少し時間をおいて、もう一度お試しください。", email, keep);
    }
    console.log("登録を受付");
    return done(email, code);
  },
};
