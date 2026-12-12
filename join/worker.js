// 1週間サブスクパスの登録フォーム（Cloudflare の yosou-join。ログインなしで開ける）。
// note で買った人がメールアドレスと合言葉を入れると、soccer-review の「会員の登録（フォーム）」を起動し、
// 1〜2分で会員版（yosou-book）にログインできるようになる。
// 必要なもの：Worker のシークレット GH_TOKEN（soccer-review の Actions 読み書き・Contents 読み取り）

const REVIEW = "ochihiro1026-dev/soccer-review";
const MEMBERS_URL = "https://yosou-book.yosou-book.workers.dev/";
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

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

const form = (msg = "", email = "") =>
  page(
    "登録",
    `${msg ? `<div class="card ng">${msg}</div>` : ""}
<div class="card"><form method="post" action="/">
<label for="email">メールアドレス</label>
<input id="email" name="email" type="email" autocomplete="email" inputmode="email" required value="${esc(email)}" placeholder="例）name@example.com">
<p class="note">ログインのたびに、このアドレスへコードが届きます。受け取れるアドレスを入れてください。</p>
<label for="code">合言葉</label>
<input id="code" name="code" type="text" autocapitalize="characters" autocomplete="off" required placeholder="例）ABCD-1234">
<p class="note">note の「1週間サブスクパス」の有料部分に書いてあります。</p>
<label class="chk"><input type="checkbox" name="agree" value="1" required><span>20歳以上です。予想は試合の分析情報で、結果を保証するものではないことを了承します。合言葉とログインは購入した本人だけが使います。</span></label>
<button type="submit">登録する</button>
</form></div>
<div class="card note">見られる期間は登録した日から7日間です。会員中に次のパスで登録すると、7日延長されます。</div>`,
  );

const done = (email) =>
  page(
    "登録を受け付けました",
    `<div class="card"><h2 class="ok" style="margin-top:0">登録を受け付けました</h2>
<ol><li>1〜2分待ってから、下のボタンで会員ページを開く</li><li>登録したメールアドレス（${esc(email)}）を入れる</li><li>メールで届いたコードを入れるとログインできます</li></ol>
<a class="btn" href="${MEMBERS_URL}">会員ページを開く</a>
<p class="note">「アクセスできません」と出たら、もう1〜2分待ってからやり直してください。iPhone は共有ボタン →「ホーム画面に追加」でアプリのように使えます。</p></div>`,
  );

async function validCode(env, code) {
  const r = await gh(env, "/contents/members/pass.json?ref=main", { headers: { Accept: "application/vnd.github.raw+json" } });
  if (!r.ok) throw new Error(`pass.json ${r.status}`);
  const pass = await r.json();
  const t = todayJST();
  return (pass.codes || []).some((c) => normCode(c.code) === code && c.from <= t && t <= c.to);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/") return new Response("Not found", { status: 404 });
    if (request.method === "GET") return form();
    if (request.method !== "POST") return new Response("Method not allowed", { status: 405 });

    const f = await request.formData();
    const email = String(f.get("email") || "").trim().toLowerCase();
    const code = normCode(f.get("code"));
    if (!EMAIL_RE.test(email) || email.length > 200) return form("メールアドレスの形が正しくありません。", email);
    if (!f.get("agree")) return form("確認事項にチェックを入れてください。", email);
    if (code.length < 4) return form("合言葉を入れてください。", email);
    if (!env.GH_TOKEN) return form("ただいま登録を受け付けられません。時間をおいてお試しください。", email);

    try {
      if (!(await validCode(env, code))) return form("合言葉が違うか、使える期間が過ぎています。note の購入ページの合言葉をもう一度確かめてください。", email);
      const r = await gh(env, "/actions/workflows/join.yml/dispatches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ref: "main", inputs: { email, code } }),
      });
      if (r.status !== 204) throw new Error(`dispatch ${r.status} ${(await r.text()).slice(0, 200)}`);
    } catch (e) {
      console.log("登録できず:", String(e));
      return form("ただいま混み合っています。少し時間をおいて、もう一度お試しください。", email);
    }
    console.log("登録を受付");
    return done(email);
  },
};
