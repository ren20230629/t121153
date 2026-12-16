import re

# ============================================================
# ページ分割・出典タグ付け(Dify コードノード)
#   入力 : text(テキスト抽出ノードの出力) / file_name(アップロードしたファイル名) / source_name(出典に書く元ファイル名。省略可)
#          marker_pos(ページ番号の位置: 先頭 / 末尾) / front_pages(番号のない先頭ページ数。省略時は自動)
#   出力 : summary(変換結果の要約と注意) / text_01〜text_10(ナレッジ登録用テキスト。1つ 75,000 字以下)
# テキスト抽出ノードは PDF の全ページを区切りなしで連結して返すため、ページの境目は本文中のページ番号
# (「2/4」「- 12 -」「Page 12」など)が 1 ずつ増える並びを探して推定する。推定できない資料はページなしのブロックにする。
# ============================================================

BLOCK_MAX = 700        # 1ブロックの最大文字数(超えるページは「(続きn)」に分ける)
PART_MAX = 75000       # 出力1つあたりの最大文字数(Dify のコードノードの文字列上限 80,000 字に収める)
PART_COUNT = 10
TOC_NOTE = "(目次ページのため本文なし)"

# ページ番号の書き方の候補。(名前, 番号 n のページ番号に一致する正規表現を作る関数)
# テキスト抽出では前のページの最終行とページ番号がつながる(例:「85」+「3/4」→「853/4」)ため、番号の直前の文字は問わない
# 番号がページ先頭にある資料は、番号の後ろが改行になる。ページ末尾にある資料は、番号の後ろに次のページの先頭行がつながるので改行を求めない
EOL = r"[ \t]*(?=\n|$)"
PATTERNS = [
    ("n/N 形式", lambda n, total, eol: r"%d\s*/\s*%s(?!\d)%s" % (n, total, eol)),
    ("- n - 形式", lambda n, total, eol: r"[-‐–—―]\s*%d\s*[-‐–—―]%s" % (n, eol)),
    ("Page n 形式", lambda n, total, eol: r"(?i:page)\s*%d(?!\d)" % n),
    ("n ページ形式", lambda n, total, eol: r"(?<!\d)%d\s*ページ%s" % (n, eol)),
]


def find_run(text, name, make, at_end):
    """ページ番号が 1 から 1 ずつ増える並びを前から順に探す。戻り値: [(番号, 開始位置, 終了位置), ...]"""
    total = ""
    if name.startswith("n/N"):
        # 総ページ数 N は、行末にある「数字/数字」で最も多い分母とする(本文中の分数などを除く)
        totals = {}
        for m in re.finditer(r"\d\s*/\s*(\d{1,4})" + (r"(?!\d)" if at_end else EOL), text):
            totals[m.group(1)] = totals.get(m.group(1), 0) + 1
        if not totals:
            return []
        total = max(totals, key=lambda k: totals[k])
    run, pos, n = [], 0, 1
    while n <= (int(total) if total else 9999):
        m = re.compile(make(n, total, "" if at_end else EOL)).search(text, pos)
        if not m:
            break
        run.append((n, m.start(), m.end()))
        pos, n = m.end(), n + 1
    return run


def is_toc(body):
    return len(re.findall(r"[・.·…‥]{8,}", body)) >= 2 or len(re.findall(r"\.{4,}\s*\d", body)) >= 3


def split_long(body):
    """長いページを行の区切りで BLOCK_MAX 字以下に分ける"""
    out, cur = [], ""
    for line in body.split("\n"):
        while len(line) > BLOCK_MAX:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:BLOCK_MAX])
            line = line[BLOCK_MAX:]
        if cur and len(cur) + 1 + len(line) > BLOCK_MAX:
            out.append(cur)
            cur = line
        else:
            cur = (cur + "\n" + line) if cur else line
    if cur.strip():
        out.append(cur)
    return out


def clean(body):
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{2,}", "\n", body)   # ブロック内に空行を残さない(空行はブロックの区切りに使う)
    return body.strip()


def main(text: str, file_name: str, source_name: str, marker_pos: str, front_pages: str) -> dict:
    src = (source_name or "").strip() or (file_name or "").strip() or "(資料名未指定)"
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    notes = []
    if not t.strip():
        out = {"summary": "テキストを抽出できませんでした。画像だけの PDF(スキャン)は変換できません。"}
        out.update({"text_%02d" % (i + 1): "" for i in range(PART_COUNT)})
        return out

    # ---- 1. ページの境目を推定する ----
    best_name, best = "", []
    at_end = "末尾" in (marker_pos or "")
    for name, make in PATTERNS:
        run = find_run(t, name, make, at_end)
        if len(run) > len(best):
            best_name, best = name, run
    pages = []   # [(ページ表記, 本文)]
    if len(best) >= 2:
        cuts = [e if at_end else s for _, s, e in best]
        head = t[:cuts[0]]
        try:
            front = int(str(front_pages).strip()) if str(front_pages or "").strip() else None
        except ValueError:
            front = None
        if at_end:
            # 番号がページ末尾: 1 つ目の番号までが 1 ページ目
            front = front or 0
            segs = [head] + [t[cuts[i]:cuts[i + 1]] for i in range(len(cuts) - 1)]
            rest = t[cuts[-1]:]
            for i, seg in enumerate(segs):
                pages.append(("%dページ" % (i + 1 + front), seg))
            if rest.strip():
                pages.append(("%dページ" % (len(segs) + 1 + front), rest))
                notes.append("最後のページ番号より後ろに本文があります。裏表紙などとして 1 ページ分に数えました。")
        else:
            # 番号がページ先頭: 1 つ目の番号より前は、番号のない表紙など
            if front is None:
                front = 1 if head.strip() else 0
            if head.strip():
                pages.append(("1ページ" if front <= 1 else "1〜%dページ" % front, head))
            for i in range(len(cuts)):
                seg = t[cuts[i]:cuts[i + 1]] if i + 1 < len(cuts) else t[cuts[i]:]
                pages.append(("%dページ" % (i + 1 + front), seg))
            if front > 1:
                notes.append("番号のない先頭 %d ページは境目が分からないため、1 つのブロックにまとめました。" % front)
        notes.insert(0, "ページ番号の推定: %s の並びを %d ページ分検出しました(番号の位置: %s)。" % (best_name, len(best), "末尾" if at_end else "先頭"))
        notes.append("出典のページは PDF の通し番号(表紙を 1 ページ目)として付けています。原本と数ページを見比べて確認してください。")
    else:
        pages.append(("", t))
        notes.append("ページ番号の並びを検出できませんでした。出典タグにページを付けていません(資料名のみ)。")

    # ---- 2. ブロックにして出典タグを付ける ----
    blocks, toc = [], 0
    for label, body in pages:
        body = clean(body)
        if not body:
            continue
        if label and is_toc(body):
            body = TOC_NOTE
            toc += 1
        for k, piece in enumerate(split_long(body), 1):
            if label:
                tag = "【出典: %s | %s%s】" % (src, label, "" if k == 1 else "(続き%d)" % k)
            else:
                tag = "【出典: %s】" % src
            blocks.append(tag + "\n" + piece)
    if toc:
        notes.append("目次と判定した %d ページは本文を「%s」に置き換えました。" % (toc, TOC_NOTE))

    # ---- 3. 75,000 字ごとに出力を分ける(ブロックの途中では切らない) ----
    parts, cur = [], ""
    for b in blocks:
        if cur and len(cur) + 2 + len(b) > PART_MAX:
            parts.append(cur)
            cur = b
        else:
            cur = (cur + "\n\n" + b) if cur else b
    if cur:
        parts.append(cur)
    if len(parts) > PART_COUNT:
        notes.append("出力が %d 個を超えたため、後ろの %d 個分は出力していません。PDF を分けて実行してください。" % (PART_COUNT, len(parts) - PART_COUNT))
        parts = parts[:PART_COUNT]
    head = "資料名: %s / ブロック数: %d / 出力: text_01〜text_%02d(合計 %d 字)" % (src, len(blocks), len(parts), sum(len(p) for p in parts))
    out = {"summary": head + "\n" + "\n".join("・" + n for n in notes)}
    for i in range(PART_COUNT):
        out["text_%02d" % (i + 1)] = parts[i] if i < len(parts) else ""
    return out
