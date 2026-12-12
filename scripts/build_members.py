"""会員版を自分用の docs/index.html から作る。index.html や js を変えたら実行する（更新のワークフローでも毎回実行して揃える）。
- docs/members/：GitHub Pages 上の会員版（js・アイコン・データは自分用のものを ../ で使う）
- site/：Cloudflare（yosou-book.yosou-book.workers.dev）で公開する会員版だけのフォルダ。
  自分用（まとめ・振り返り付き）は入れないので、会員のアドレスからは自分用にたどり着けない
    python3 scripts/build_members.py
"""
import json
import os
import re
import shutil

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
OUT = os.path.join(ROOT, "members")
SITE = os.path.join(ROOT, "..", "site")
NAME, SHORT = "サッカー予想ブック", "予想ブック"


def build():
    os.makedirs(OUT, exist_ok=True)
    s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    s = s.replace('<html lang="ja">', '<html lang="ja" data-mode="members">', 1)
    s = re.sub(r'\s*<button data-tab="(note|review)">[^<]*</button>', "", s)
    s = s.replace('href="icons/', 'href="../icons/').replace('src="js/', 'src="../js/')
    assert 'data-tab="note"' not in s and 'data-tab="review"' not in s
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(s)

    man = json.load(open(os.path.join(ROOT, "manifest.webmanifest"), encoding="utf-8"))
    man.update({"name": NAME, "short_name": SHORT, "start_url": "./", "scope": "./"})
    for ic in man.get("icons", []):
        ic["src"] = "../" + ic["src"]
    json.dump(man, open(os.path.join(OUT, "manifest.webmanifest"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    sw = sw.replace('const CACHE = "yosou-v', 'const CACHE = "yosoum-v').replace('k.indexOf("yosou-v") === 0', 'k.indexOf("yosoum-v") === 0')
    sw = sw.replace('"./js/app.js", "./js/handicap.js"', '"../js/app.js", "../js/handicap.js"').replace('"./icons/icon-192.png"', '"../icons/icon-192.png"')
    assert "yosoum-v" in sw and "../js/app.js" in sw
    open(os.path.join(OUT, "sw.js"), "w", encoding="utf-8").write(sw)
    print("会員版を作りました:", OUT)


def build_site():
    """Cloudflare 用：会員版を一番上（/）に置いた、自分用を含まないフォルダを作る。"""
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, "data"))
    s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    s = s.replace('<html lang="ja">', '<html lang="ja" data-mode="members" data-base="">', 1)
    s = re.sub(r'\s*<button data-tab="(note|review)">[^<]*</button>', "", s)
    assert 'data-tab="note"' not in s and 'data-tab="review"' not in s
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(s)
    shutil.copytree(os.path.join(ROOT, "js"), os.path.join(SITE, "js"))
    shutil.copytree(os.path.join(ROOT, "icons"), os.path.join(SITE, "icons"))
    for f in ("latest.json", "history.json"):
        if os.path.exists(os.path.join(ROOT, "data", f)):
            shutil.copy(os.path.join(ROOT, "data", f), os.path.join(SITE, "data", f))
    man = json.load(open(os.path.join(ROOT, "manifest.webmanifest"), encoding="utf-8"))
    man.update({"name": NAME, "short_name": SHORT, "start_url": "./", "scope": "./"})
    json.dump(man, open(os.path.join(SITE, "manifest.webmanifest"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    sw = sw.replace('const CACHE = "yosou-v', 'const CACHE = "yosoum-v').replace('k.indexOf("yosou-v") === 0', 'k.indexOf("yosoum-v") === 0')
    assert "yosoum-v" in sw
    open(os.path.join(SITE, "sw.js"), "w", encoding="utf-8").write(sw)
    # 以前の /members/ を開いた人は一番上へ
    os.makedirs(os.path.join(SITE, "members"))
    open(os.path.join(SITE, "members", "index.html"), "w", encoding="utf-8").write(
        '<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=../"><a href="../">サッカー予想ブック</a>')
    print("Cloudflare 用の会員版を作りました:", os.path.abspath(SITE))


if __name__ == "__main__":
    build()
    build_site()
