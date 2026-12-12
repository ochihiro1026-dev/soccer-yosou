"""会員版（docs/members/）を自分用の docs/index.html から作る。
まとめ・振り返りタブを外し、js・アイコン・データは自分用と同じものを使う（../ を付ける）。
index.html を変えたら実行する（更新のワークフローでも毎回実行して揃える）。
    python3 scripts/build_members.py
"""
import json
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
OUT = os.path.join(ROOT, "members")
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


if __name__ == "__main__":
    build()
