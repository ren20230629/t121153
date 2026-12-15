# -*- coding: utf-8 -*-
"""リリースノートを「項目 1 件 = 1 ブロック」に作り直す(ナレッジ v5 → v6)。
使い方: python3 rn_rechunk.py <v5 のナレッジフォルダ> <v6 の出力フォルダ>
- 項目番号(XGMC2-10549-ER006 など)のある版: 項目ごとに区切り、先頭に 版・種別・項目番号・対象機種 の行を付ける
- 項目番号のない版: ページ単位のまま、先頭に 版(と、そのブロックが属するリリース情報の版)の行を付ける
出典タグ(元ファイル名とページ)は変えない。"""
import re, sys, os, shutil, collections, unicodedata
SRC, DST = sys.argv[1], sys.argv[2]
RN = "01_APRESIA_MC_v5/01-6_APRESIA_リリースノート集.txt"
LIMIT = 620                      # 1 ブロック全体の目安(字)。v5 のほかの資料と同じく 512 トークンに収まる長さ
ID = re.compile(r"^\s*([A-Z0-9]+-\d{5}-(RC|ER)\d{3})\.?\s*$")
KINDS = ["注意事項", "機能追加", "仕様変更", "修正", "既知の問題"]
MODEL = re.compile(r"(?<![A-Za-z0-9])((?:XGMC|CGMC|XGML|CGML|GMC|XGAL)-\d{4}[A-Z0-9]*(?:-(?:PSR|P|DC48V|DC110V|ALM))?(?:/(?:PSR|ALM))?|X2L-[A-Z]+\d{4}|XGMU-SNMP)(?![A-Za-z0-9])")
nf = lambda s: unicodedata.normalize("NFKC", s)
SKIPPED = collections.Counter()

def models_in(text):
    out = []
    for m in MODEL.findall(nf(text)):
        if m not in out: out.append(m)
    return out

def emit(out, src, page, head, lines):
    """head(文脈の行)+本文を LIMIT 字以内のブロックに分けて出力する"""
    lines = [l.rstrip() for l in lines if l.strip()]
    if not lines: return
    body = "".join(lines)
    if page == 1 and len(body) < 200 and "。" not in body:
        SKIPPED["表紙"] += 1; return                          # 表紙(資料名と資料番号だけ。出典タグと同じ内容)
    if re.fullmatch(r"(本バージョンでは、?下記の.{2,12}(されています|があります)。\s*)+", body):
        SKIPPED["前置き"] += 1; return                        # 「本バージョンでは、下記の機能が追加されています。」だけのブロック
    parts, cur, n = [], [], 0
    room = max(250, LIMIT - len(head) - len(src) - 20)      # 出典タグと文脈の行も含めて LIMIT 字に収める
    for l in lines:
        if cur and n + len(l) > room: parts.append(cur); cur, n = [], 0
        cur.append(l); n += len(l) + 1
    parts.append(cur)
    for i, p in enumerate(parts, 1):
        tag = "【出典: %s | %dページ%s】" % (src, page, "" if i == 1 else "(続き%d)" % i)
        out.append("\n".join([tag, head + ("" if i == 1 else " (続き)")] + p))

def doc_label(src):
    m = re.match(r"(.+?)_リリースノート_Ver\.([\d.]+)_", src)
    return "%sシリーズ リリースノート Ver.%s" % (m.group(1), m.group(2)), m.group(2)

def rechunk(src, pages, stats):
    label, ver = doc_label(src)
    out = []
    seq = [(pg, l) for pg, text in pages.items() for l in text.split("\n")]
    seq = [(pg, l) for pg, l in seq if not re.fullmatch(r"\s*\d+/\d+\s*", l)]          # ページ番号の行(14/28)を除く
    has_id = any(ID.match(l) for _, l in seq)
    if not has_id:
        # 項目番号のない版: ページ単位。ブロックが属する「Ver.x.xx.xx リリース情報」を文脈の行に入れる
        rel = ""
        for pg in pages:
            ls = [l for p, l in seq if p == pg]
            m = [re.search(r"Ver\.?\s*(\d+\.\d+\.\d+)\s*リリース情報", nf(l)) for l in ls]
            first = next((x.group(1) for x in m if x), None)
            head = label + (" / Ver.%s のリリース情報" % (first or rel) if (first or rel) else "")
            if first: rel = [x.group(1) for x in m if x][-1]
            emit(out, src, pg, head, ls)
        stats[src] = ("ページ単位", len(out), 0)
        return out
    kind, item, loose, items = "", None, [], 0
    def flush_loose(next_is_id):
        nonlocal loose
        ls = [(p, l) for p, l in loose if l.strip()]
        loose = []
        if next_is_id and ls and len(ls[-1][1].strip()) <= 24 and not re.search(r"[。、]", ls[-1][1]):
            ls = ls[:-1]                                                              # 項目の直前にある分類見出し(「インターフェース」など)
        for pg in dict.fromkeys(p for p, _ in ls):                                    # ページごとに分けて、出典のページを正しく保つ
            emit(out, src, pg, label + (" / " + kind if kind else ""), [l for p, l in ls if p == pg])
    def flush_item():
        nonlocal item, items
        if not item: return
        pg, iid, k, body = item
        ms = models_in("\n".join(body))
        head = "%s / %s / 項目番号 %s" % (label, k or "項目", iid) + (" / 対象機種: " + "、".join(ms[:6]) + (" ほか" if len(ms) > 6 else "") if ms else "")
        emit(out, src, pg, head, body); items += 1; item = None
    closed = False
    for pg, l in seq:
        s = l.strip()
        mi = ID.match(l)
        if mi:
            flush_item(); flush_loose(True)
            item = (pg, mi.group(1), kind, []); closed = False
        elif nf(s) in KINDS or re.match(r"前回リリースバージョン", s):
            flush_item(); flush_loose(False)
            if nf(s) in KINDS: kind = nf(s)
            else: kind = "対象機種"; loose.append((pg, l))
        elif item and not closed:
            item[3].append(l)
            # 項目の最後の欄: 機能追加・仕様変更・修正(RC)は「対象ファームウェア」、既知の問題(ER)は「関連」
            if (item[1][-5:-3] == "RC" and s.startswith("対象ファームウェア")) or (item[1][-5:-3] == "ER" and re.match(r"関連\s", s + " ")):
                closed = True
        elif item and closed:
            # 最後の欄の折り返し(読点で終わる行の続き)は項目に含め、それ以外は項目の後の補足として別ブロックにする
            if not loose and item[3] and item[3][-1].rstrip().endswith("、") and s: item[3].append(l)
            else: loose.append((pg, l))
        else:
            loose.append((pg, l))
    flush_item(); flush_loose(False)
    stats[src] = ("項目単位", len(out), items)
    return out

def main():
    if os.path.exists(DST): shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    text = open(os.path.join(SRC, RN), encoding="utf-8").read()
    docs = collections.OrderedDict()
    for b in re.split(r"\n\n(?=【出典:)", text.strip()):
        m = re.match(r"【出典: (.+?) \| (\d+)ページ(?:\(続き\d+\))?】\n?", b)
        docs.setdefault(m.group(1), collections.OrderedDict()).setdefault(int(m.group(2)), []).append(b[m.end():])
    stats, out = collections.OrderedDict(), []
    for src, pg in docs.items():
        out += rechunk(src, collections.OrderedDict((k, "\n".join(v)) for k, v in pg.items()), stats)
    open(os.path.join(DST, RN), "w", encoding="utf-8").write("\n\n".join(out) + "\n")
    for k, v in stats.items(): print("%-52s %s ブロック %d 項目 %d" % (k, *v))
    index(out)
    print("作らなかったブロック:", dict(SKIPPED))
    hist = os.path.join(DST, "01_APRESIA_MC_v5/00_更新履歴_01_APRESIA_MC.md")
    h = open(hist, encoding="utf-8").read().replace("\n- 版5.0", "\n- 版6.0 / 2026-12-15 / リリースノートを項目 1 件ごとのブロックに作り直し(各ブロックに 版・種別・項目番号・対象機種 を記載)。"
        "機種別のリリースノート項目一覧を追加。収録資料は版5.0 と同じ\n- 版5.0", 1)
    open(hist, "w", encoding="utf-8").write(h)
    os.rename(os.path.join(DST, "01_APRESIA_MC_v5"), os.path.join(DST, "01_APRESIA_MC_v6"))

def index(blocks):
    """系統ごとの最新版のリリースノートについて、機種別の項目一覧(どの機種の記載がどの項目・ページにあるか)を作る"""
    items = collections.OrderedDict()      # (src, 項目番号) -> [ページ, 種別, カテゴリ, 本文]
    for b in blocks:
        ls = b.split("\n")
        m = re.match(r"【出典: (.+?) \| (\d+)ページ", ls[0]); h = re.search(r" / (注意事項|機能追加|仕様変更|修正|既知の問題) / 項目番号 (\S+)", ls[1])
        if not h: continue
        e = items.setdefault((m.group(1), h.group(2)), [int(m.group(2)), h.group(1), "", ""])
        c = re.match(r"カテゴリ\s+(.+)", ls[2]) if len(ls) > 2 else None
        if c and not e[2]: e[2] = c.group(1).strip()
        e[3] += "\n".join(ls[2:]) + "\n"
    latest = {}
    for (src, _) in items:
        fam, ver = src.split("_リリースノート_")[0], tuple(int(x) for x in doc_label(src)[1].split("."))
        if ver > latest.get(fam, ((), ""))[0]: latest[fam] = (ver, src)
    out = ["# リリースノート項目一覧(機種別)", "",
           "最新版のリリースノートに記載されている項目を、機種ごとに一覧にしたものです。各項目の内容は、出典のリリースノートの該当ページを参照してください。", ""]
    for fam, (ver, src) in latest.items():
        label = doc_label(src)[0]
        per = collections.OrderedDict()
        for (s, iid), (pg, kind, cat, body) in items.items():
            if s != src: continue
            for mdl in models_in(body):
                per.setdefault(mdl, collections.OrderedDict()).setdefault(kind, []).append("%s(%dページ、%s)" % (iid, pg, cat or "分類なし"))
        allk = collections.OrderedDict()
        for (s, iid), (pg, kind, cat, body) in items.items():
            if s == src: allk.setdefault(kind, []).append("%s(%dページ、%s)" % (iid, pg, cat or "分類なし"))
        emit_list(out, "【出典: %s | 項目一覧】" % src, "%s(最新版)に記載されている全項目の一覧(種別ごと)。" % label,
                  ["%s %d 件: %s" % (k, len(v), "、".join(v)) for k, v in allk.items()])
        for mdl, kinds in per.items():
            tag = "【出典: %s | 機種別の項目一覧】" % src
            head = "%s について、%s(最新版)に記載されている項目の一覧。" % (mdl, label)
            lines = ["%s: %s" % (k, "、".join(v)) for k, v in kinds.items()]
            emit_list(out, tag, head, lines)
    open(os.path.join(DST, "01_APRESIA_MC_v5/00_補足_リリースノート項目一覧(XGMC-2016).md"), "w", encoding="utf-8").write("\n".join(out).rstrip() + "\n")
    print("項目一覧: %d 機種" % sum(1 for l in out if l.startswith("【出典:") ))

def emit_list(out, tag, head, lines):
    cur, n, first = [], 0, True
    def fl():
        nonlocal cur, n, first
        if cur: out.extend([tag, head + ("" if first else "(続き)")] + cur + [""]); first = False
        cur, n = [], 0
    for l in lines:
        while len(l) > 420:                                   # 1 行が長い種別は、項目の区切りで分ける
            k = l.rfind("、", 0, 420); cur.append(l[:k]); fl(); l = l.split(": ")[0] + "(続き): " + l[k + 1:]
        if n + len(l) > 420: fl()
        cur.append(l); n += len(l)
    fl()

if __name__ == "__main__":
    main()
