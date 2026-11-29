import sys, os, re, glob, io, csv, runpy, contextlib, collections, shutil, pypdfium2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import names, kiki_conv
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
K4 = S + "/k4/06_ナレッジ登録用_v4_3ナレッジ版/"
OUT = S + "/k5/ナレッジ登録用_v5/"
TAG = re.compile(r"^【出典:\s*(.+?)\s*\|\s*(.+?)】\r?\n?")
TOC_NOTE = "(目次ページのため本文なし。原本の該当ページを参照)"
BLOCK_MAX = 600
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path(os.path.dirname(os.path.abspath(__file__)) + "/seiri.py")
rows, recv = g["rows"], g["recv"]
judge = {r[2]: r[5] for r in rows}; kn_of = {r[2]: r[0] for r in rows}

# ---------- 1. v4 のブロックを読み込む(元ファイルごと、登録ファイルの区分つき) ----------
v4 = collections.OrderedDict(); group_of = {}
for f in sorted(glob.glob(K4 + "*/*.txt")):
    grp = re.sub(r"(_p\d+)?\.txt$", "", os.path.basename(f))
    for b in re.split(r"\r?\n\r?\n(?=【出典:)", open(f, encoding="utf-8").read().replace("\r\n", "\n")):
        m = TAG.match(b)
        if not m: continue
        v4.setdefault(m.group(1), []).append((m.group(2), b[m.end():].rstrip("\n")))
        group_of.setdefault(m.group(1), grp)

# ---------- 2. PDF → ブロック ----------
def is_toc(body):
    return len(re.findall(r"[・.·…‥]{8,}", body)) >= 2 or len(re.findall(r"\.{4,}\s*\d", body)) >= 3
def split_long(body):
    out, cur = [], ""
    for line in body.split("\n"):
        while len(line) > BLOCK_MAX:
            if cur: out.append(cur); cur = ""
            out.append(line[:BLOCK_MAX]); line = line[BLOCK_MAX:]
        if cur and len(cur) + 1 + len(line) > BLOCK_MAX: out.append(cur); cur = line
        else: cur = (cur + "\n" + line) if cur else line
    if cur.strip(): out.append(cur)
    return out
def pdf_blocks(path, orig):
    pdf = pypdfium2.PdfDocument(path); out = []; stat = collections.Counter()
    for i in range(len(pdf)):
        t = pdf[i].get_textpage().get_text_range().replace("\r\n", "\n").replace("\r", "\n")
        t = re.sub(r"[ \t]+\n", "\n", t); t = re.sub(r"\n{2,}", "\n", t).strip()
        t = "".join(ch for ch in t if ch == "\n" or ch >= " ")
        page = "%dページ" % (i + 1)
        jp = len(re.findall(r"[ぁ-んァ-ヶ一-龥A-Za-z0-9]", t))
        if len(t) < 5 or jp < len(t) * 0.3:
            out.append((page, "(このページは図・画像または特殊フォントのため文字情報を抽出できません。内容は原本 %s の %d ページを参照してください)" % (orig, i + 1))); stat["抽出不可"] += 1; continue
        if is_toc(t):
            out.append((page, TOC_NOTE)); stat["目次"] += 1; continue
        for k, piece in enumerate(split_long(t), 1):
            out.append((page if k == 1 else "%s(続き%d)" % (page, k), piece))
    return out, len(pdf), stat

# ---------- 3. 収録する資料を決める ----------
docs = []   # dict(kn, group, new, orig, blocks, pages, action)
KIND_GROUP = {"コマンドリファレンス": "01-1_APRESIA_コマンドリファレンス集", "ハードウェアマニュアル": "01-2_APRESIA_ハードウェアマニュアル集", "保守マニュアル": "01-3_APRESIA_保守マニュアル集",
              "ログ・トラップ": "01-4_APRESIA_ログトラップ一覧集", "MIB": "01-5_APRESIA_MIB仕様集", "リリースノート": "01-6_APRESIA_リリースノート集", "標準仕様書": "01-7_APRESIA_標準仕様書集", "その他": "01-8_APRESIA_その他技術資料集"}
OPT = "03-1_光モジュール仕様書集(SFP・XFP・QSFP・CFP)"
def pages_of(blocks):
    ps = [int(m.group(1)) for p, _ in blocks for m in [re.match(r"(\d+)ページ", p)] if m]
    return max(ps) if ps else None
missing = []
for r in rows:
    kn, kind, old, _, _, j, _ = r
    if j.startswith("外す") or j == "差し替え": continue
    if old.endswith((".xlsx", ".xls")): continue          # Excel 由来は後で個別に処理
    if old not in v4: missing.append(old); continue
    grp = group_of[old]
    if old in ("SP61-90361A.pdf", "SP61-90362.pdf"): kn, grp = "03", OPT
    grp = grp.replace("02-1_GM3200取扱説明書(第5版・付録込み)", "02-1_GM3200取扱説明書(第5版・付録込み)")
    # 文字化けしたブロック(/g1234 のような文字コードの羅列)は、ページごとに 1 つの注記に置き換える
    cleaned, noted = [], set()
    for page, body in v4[old]:
        if len(re.findall(r"/g\d{3,5}", body)) >= 5:
            pno = re.match(r"(\d+)ページ", page).group(1)
            if pno not in noted:
                noted.add(pno)
                cleaned.append((pno + "ページ", "(このページは図・画像または特殊フォントのため文字情報を抽出できません。内容は原本 %s の %s ページを参照してください)" % (old, pno)))
        else:
            cleaned.append((page, body))
    v4[old] = cleaned
    docs.append(dict(kn=kn, group=grp, new=names.new_name(old), orig=old, blocks=v4[old], pages=pages_of(v4[old]), action="継続" if names.new_name(old) == old else "継続(出典名を変更)"))
pdfpath = {}
for z in os.listdir(S + "/manuals"):
    for dp, dn, fn in os.walk(S + "/manuals/" + z):
        for f in fn:
            if f.lower().endswith(".pdf"): pdfpath.setdefault((os.path.basename(dp), f), os.path.join(dp, f))
convstat = collections.Counter()
for r in recv:
    if not r["judge"].startswith("足す"): continue
    p = pdfpath[(r["folder"], r["name"])]
    bl, n, st = pdf_blocks(p, r["name"]); convstat.update(st)
    name = r["name"]; kind = r["kind"]
    optical = bool(re.match(r"^H-", name))
    kn = "03" if optical else "01"
    grp = OPT if optical else KIND_GROUP.get(kind if kind in KIND_GROUP else "その他")
    if "組合" in name or "紹介" in name: grp = KIND_GROUP["その他"]
    docs.append(dict(kn=kn, group=grp, new=names.new_name(name), orig=name, blocks=bl, pages=n, action="新規" if r["judge"] == "足す" else "差し替え(新版)"))
assert not missing, missing
newnames = collections.Counter(d["new"] for d in docs); assert max(newnames.values()) == 1, [k for k, v in newnames.items() if v > 1]

# ---------- 4. 書き出し ----------
shutil.rmtree(OUT, ignore_errors=True)
DIR = {"01": "01_APRESIA_MC_v5", "02": "02_NEC_GM3200_v5", "03": "03_Optical_Module_Common_v5"}
CAP = {"01": 614000, "02": 98800, "03": 98800}
for d in DIR.values(): os.makedirs(OUT + d)
files = collections.defaultdict(list)   # (kn, 登録ファイル名) → 収録した出典名
bygroup = collections.defaultdict(list)
for d in docs: bygroup[(d["kn"], d["group"])].append(d)
for (kn, grp), ds in sorted(bygroup.items()):
    ds.sort(key=lambda d: d["new"])
    parts, cur, size, cursrc = [], [], 0, []
    for d in ds:
        for page, body in d["blocks"]:
            b = "【出典: %s | %s】\n%s" % (d["new"], page, body)
            if cur and size + len(b) + 2 > CAP[kn]:
                parts.append((cur, cursrc)); cur, size, cursrc = [], 0, []
            cur.append(b); size += len(b) + 2
            if d["new"] not in cursrc: cursrc.append(d["new"])
    if cur: parts.append((cur, cursrc))
    for i, (bl, srcs) in enumerate(parts, 1):
        fn = grp + ("_p%02d" % i if len(parts) > 1 else "") + ".txt"
        open(OUT + DIR[kn] + "/" + fn, "w", encoding="utf-8", newline="\n").write("\n\n".join(bl) + "\n")
        files[(kn, fn)] = srcs
        for d in ds:
            if d["new"] in srcs: d.setdefault("files", []).append(fn)
# Excel 由来
xl = []
for old in ("SEND発生時の暫定対処（ATT変更）", "SEND発生時の暫定対処（光出力変更）", "XGMCシリーズErrorフレーム転送仕様比較_20200930"):
    shutil.copy(K4 + "01_APRESIA_MC_v4/" + old + ".txt", OUT + DIR["01"] + "/" + old + ".txt")
    xl.append(dict(kn="01", new=old + ".xlsx", orig=old + ".xlsx", files=[old + ".txt"], action="継続", pages=None, group="Excel"))
for x in sorted(glob.glob(S + "/xl/conv/*.xlsx")):
    base = os.path.basename(x)[:-5]; src = base + ".xls"; bl = []
    for title, (ws, own) in kiki_conv.load(x).items():
        bl += kiki_conv.other_sheet(title, ws, own, "【出典: %s | シート「%s」】" % (src, title.strip()))
    bl = [re.sub(r"機器仕様一覧のシート「[^」]*」。\n", "", b) for b in bl]
    bl = [re.sub(r"[ \t]+\n", "\n", b).strip() for b in bl]
    open(OUT + DIR["02"] + "/" + base + ".txt", "w", encoding="utf-8", newline="\n").write("\n\n".join(bl) + "\n")
    xl.append(dict(kn="02", new=src, orig=src, files=[base + ".txt"], action="継続(Excel をテキスト化)", pages=None, group="Excel", nblocks=len(bl)))
shutil.copy(S + "/work/kiki_v5.txt", OUT + DIR["03"] + "/機器仕様一覧 のコピー.txt")
xl.append(dict(kn="03", new="機器仕様一覧 のコピー.xlsx", orig="機器仕様一覧 のコピー.xlsx", files=["機器仕様一覧 のコピー.txt"], action="継続(全25シートで作り直し)", pages=None, group="Excel"))
alld = docs + xl

# ---------- 5. 対応表(旧名→新名)と収録文書一覧 ----------
with open(S + "/work/出典名対応表_v4→v5.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["ナレッジ(v5)", "v5 の出典名", "原本のファイル名(v4 の出典名)", "扱い", "ページ数", "登録ファイル"])
    for d in sorted(alld, key=lambda d: (d["kn"], d["new"])): w.writerow([d["kn"], d["new"], d["orig"], d["action"], d["pages"] or "", " | ".join(d.get("files", []))])
    for r in rows:
        if r[5].startswith("外す") or r[5] == "差し替え": w.writerow(["(外す)", "", r[2], r[5] + ": " + r[6], "", ""])
def kind_label(n):
    for k in ("コマンドリファレンス", "ログ・トラップ一覧", "MIB仕様", "リリースノート", "ハードウェアマニュアル", "保守マニュアル", "標準仕様書", "取扱説明書", "アプリケーションノート", "対応表"):
        if k in n: return k
    return "その他"
TITLE = {"01": "01_APRESIA_MC(アプレシア製メディアコンバーター)", "02": "02_NEC_GM3200(NEC製 GM3200・GM100・ME100・ME3200)", "03": "03_Optical_Module_Common(光モジュール・共通)"}
for kn in DIR:
    name = "00_収録文書一覧(%s).md" % DIR[kn][:-3]
    ds = sorted([d for d in alld if d["kn"] == kn], key=lambda d: (kind_label(d["new"]), d["new"]))
    blocks = ["# 収録文書一覧: %s\n\nこのナレッジに登録している資料の一覧です。出典名は「型番_資料の種類_版_資料番号」に統一しています。原本のファイル名が出典名と違う資料は、原本名を併記しています。資料数: %d" % (TITLE[kn], len(ds))]
    bykind = collections.defaultdict(list)
    for d in ds: bykind[kind_label(d["new"])].append(d)
    for k, lst in bykind.items():
        for i in range(0, len(lst), 12):
            lines = ["【出典: %s | %s】" % (name, k), "ナレッジ %s に登録している「%s」の一覧%s:" % (DIR[kn][:-3], k, "(続き)" if i else "")]
            for d in lst[i:i + 12]:
                lines.append("- %s%s%s" % (d["new"], "(%dページ)" % d["pages"] if d["pages"] else "", "。原本名: %s" % d["orig"] if d["orig"] != d["new"] else ""))
            blocks.append("\n".join(lines))
    open(OUT + DIR[kn] + "/" + name, "w", encoding="utf-8", newline="\n").write("\n\n".join(blocks) + "\n")

N = {d["orig"]: d["new"] for d in alld}
def nn(o): return N[o]
MAPPING = [
 ("XGMC-2016", "集合型。現場のファームウェアは 1.05.48", [("コマンド", nn("CommandReference_XGMC-2016-Ver.1.05.49_TD61-6275T.pdf")), ("ログ・トラップ", nn("LogTrap_XGMC-2016-Ver.1.05.49_TD61-6903E.pdf")), ("MIB", nn("MibSpec_XGMC-2016-Ver.1.05.49_TD61-6559K.pdf")), ("ハードウェア", nn("Hardware_manual_for_XGMC-2016_TD61-3666AO.pdf")), ("保守", nn("Maintenance_manual_for_XGMC-2016_TD61-4205AC.pdf")), ("仕様", nn("Specification_for_XGMC-2016_SP61-90366AH.pdf")), ("リリースノート", "XGMC-2016_リリースノート_Ver.1.05.11〜1.05.49 の各版(1.05.40〜1.05.48 は未収録)")]),
 ("GMC-2201", "単体型 1G。コマンド・ログ・MIB は XGMC-2016 シリーズの資料(Ver.1.05.49)に記載されている", [("コマンド", nn("CommandReference_XGMC-2016-Ver.1.05.49_TD61-6275T.pdf")), ("ログ・トラップ", nn("LogTrap_XGMC-2016-Ver.1.05.49_TD61-6903E.pdf")), ("MIB", nn("MibSpec_XGMC-2016-Ver.1.05.49_TD61-6559K.pdf")), ("ハードウェア", nn("Hardware_manual_for_GMC-2201_TD61-8667A.pdf")), ("保守", nn("Maintenance_manual_for_GMC-2201_TD61-8858.pdf")), ("仕様", nn("Specification_for_GMC-2201_SP61-90817A.pdf")), ("リリースノート", nn("ReleaseNotes_XGMC-2016-Ver.1.05.49_TD61-8607.pdf"))]),
 ("XGMC-2001L", "単体型 10G", [("コマンド", nn("CommandReference_XGMC-2001L-Ver.1.05_TD61-6276E.pdf")), ("ログ・トラップ", nn("LotTrap_XGMC-2001L-Ver.1.05_TD61-4152F.pdf")), ("MIB", nn("MibSpec_XGMC-2001L-Ver.1.05_TD61-4151G.pdf")), ("ハードウェア", nn("Hardware_manual_for_XGMC-2001L_TD61-3667P.pdf")), ("仕様", nn("Specification_for_XGMC-2001L_SP61-90367S.pdf")), ("リリースノート", nn("ReleaseNote_XGMC-2001L-Ver.1.05.11_TD61-4153J.pdf"))]),
 ("XGMC-2001LDW", "単体型 10G(DWDM)。コマンド・ログ・MIB・リリースノートは XGMC-2001L シリーズの資料を使う(XGMC-2001LDW は同シリーズの対象機種)", [("コマンド", nn("CommandReference_XGMC-2001L-Ver.1.05_TD61-6276E.pdf")), ("ログ・トラップ", nn("LotTrap_XGMC-2001L-Ver.1.05_TD61-4152F.pdf")), ("MIB", nn("MibSpec_XGMC-2001L-Ver.1.05_TD61-4151G.pdf")), ("ハードウェア", nn("Hardware_manual_for_XGMC-2001LDW_TD61-4311G.pdf")), ("保守", nn("XGMC-2001LDW保守マニュアル_ TD61-4310.pdf")), ("仕様", nn("Specification_for_XGMC-2001LDW_SP61-90442K.pdf")), ("リリースノート", nn("ReleaseNote_XGMC-2001L-Ver.1.05.11_TD61-4153J.pdf"))]),
 ("XGMC-2101X-PSR", "単体型 10G", [("コマンド", nn("CommandReference_XGMC-2101X-Ver.1.05_TD61-6562G.pdf")), ("ログ・トラップ", nn("LogTrap_XGMC-2101X-Ver.1.05_TD61-6564.pdf")), ("MIB", nn("MibSpec_XGMC-2101X-Ver.1.05_TD61-6563.pdf")), ("ハードウェア", nn("Hardware_manual_for_XGMC-2101X-PSR_TD61-6619A.pdf")), ("保守", nn("Maintenance_manual_for_XGMC-2101X-PSR_TD61-6620.pdf")), ("仕様", nn("Specification_for_XGMC-2101X-PSR_SP61-90652A.pdf")), ("リリースノート", nn("ReleaseNotes_XGMC-2101X-Ver.1.05.36_TD61-6569.pdf"))]),
 ("XGMC-2101LDW-PSR", "単体型 10G(DWDM)。コマンドは XGMC-2101X シリーズのコマンドリファレンスを使う(本文に XGMC-2101LDW の記載あり)。ログ・トラップと MIB は XGMC-2101X の資料に型番の記載がなく、XGMC-2016 シリーズの資料(Ver.1.05.49)を参照する", [("コマンド", nn("CommandReference_XGMC-2101X-Ver.1.05_TD61-6562G.pdf")), ("ログ・トラップ", nn("LogTrap_XGMC-2016-Ver.1.05.49_TD61-6903E.pdf")), ("MIB", nn("MibSpec_XGMC-2016-Ver.1.05.49_TD61-6559K.pdf")), ("ハードウェア", nn("Hardware_manual_for_XGMC-2101LDW-PSR_TD61-6823.pdf")), ("仕様", nn("Specification_for_XGMC-2101LDW-PSR_SP61-90696.pdf"))]),
 ("GMC-2001", "単体型 1G", [("コマンド", nn("CommandReference_GMC-2001-Ver.1.05_TD61-6277F.pdf")), ("ログ・トラップ", nn("LogTrap_GMC-2001-Ver.1.05_TD61-4156F.pdf")), ("MIB", nn("MibSpec_GMC-2001-Ver.1.05_TD61-4155J.pdf")), ("ハードウェア", nn("Hardware_manual_for_GMC-2001_TD61-3907R.pdf")), ("保守", nn("TD61-4278.pdf")), ("仕様", nn("Specification_for_GMC-2001_SP61-90399O.pdf")), ("リリースノート", nn("ReleaseNote_GMC-2001-Ver.1.05.11_TD61-4157K.pdf"))]),
 ("GMC-2101", "単体型 1G。コマンド・ログ・MIB・リリースノートは GMC-2001 シリーズの資料を使う(コマンドリファレンスの本文に GMC-2101 の記載あり)", [("コマンド", nn("CommandReference_GMC-2001-Ver.1.05_TD61-6277F.pdf")), ("ログ・トラップ", nn("LogTrap_GMC-2001-Ver.1.05_TD61-4156F.pdf")), ("MIB", nn("MibSpec_GMC-2001-Ver.1.05_TD61-4155J.pdf")), ("ハードウェア", nn("Hardware_manual_for_GMC-2101_TD61-4669L.pdf")), ("仕様", nn("Specification_for_GMC-2101_SP61-90508K.pdf"))]),
 ("GMC-2101-PSR", "単体型 1G(電源冗長)。コマンド・ログ・MIB・リリースノートは GMC-2001 シリーズの資料を使う", [("コマンド", nn("CommandReference_GMC-2001-Ver.1.05_TD61-6277F.pdf")), ("ログ・トラップ", nn("LogTrap_GMC-2001-Ver.1.05_TD61-4156F.pdf")), ("MIB", nn("MibSpec_GMC-2001-Ver.1.05_TD61-4155J.pdf")), ("ハードウェア", nn("Hardware_manual_for_GMC-2101-PSR_TD61-4881H.pdf")), ("仕様", nn("Specification_for_GMC-2101-PSR_SP61-90519K.pdf"))]),
 ("CGMC-2101LDW", "単体型 100G", [("コマンド", nn("CommandReference_CGMC-2101LDW-Ver.1.05_TD61-7898C.pdf")), ("ログ・トラップ", nn("LogTrap_CGMC-2101LDW-Ver.1.05_TD61-7900.pdf")), ("MIB", nn("MibSpec_XGMC-2016-Ver.1.05.49_TD61-6559K.pdf")), ("ハードウェア", nn("Hardware_manual_for_CGMC-2101LDW_TD61-7675A.pdf")), ("保守", nn("Maintenance_manual_for_CGMC-2101LDW_TD61-7676A.pdf")), ("仕様", nn("CGMC-2101LDW_SP61-90725B.pdf"))]),
 ("CGMC-2101LDW2", "単体型 100G。収録しているのは標準仕様書のみ", [("仕様", nn("CGMC-2101LDW2_SP61-90853A.pdf"))]),
 ("XGMC-2116", "集合型。収録しているのは標準仕様書と、XGMC-2016 との製品組合せ対応表のみ", [("仕様", nn("XGMC-2116_SP61-90816.pdf")), ("組合せ", nn("TD61-9183_XGMC-2116_XGMC-2016組合対応表.pdf"))]),
]
mname = "00_機種と資料の対応表(01_APRESIA_MC).md"
mb = ["# 機種と資料の対応表(アプレシア製メディアコンバーター)\n\n機種ごとに、どの資料を見ればよいかの対応表です。コマンドリファレンスなどは資料名が代表機種(XGMC-2016、XGMC-2001L、GMC-2001 など)になっているため、資料名に型番が無い機種はこの表で確認します。"]
for model, note, items in MAPPING:
    mb.append("【出典: %s | %s】\n%s の資料の対応。%s。\n" % (mname, model, model, note) + "\n".join("- %s の%s: %s" % (model, k, v) for k, v in items))
open(OUT + DIR["01"] + "/" + mname, "w", encoding="utf-8", newline="\n").write("\n\n".join(mb) + "\n")
HIST = {"01": "コマンドリファレンス・ログ・MIB を最新版のみに整理(旧版 12 資料を除外)。XGMC-2001LSS を対象外として除外。GMC-2201・XGMC-2116・CGMC-2101LDW2 ほかの資料を追加。出典名を「型番_資料の種類_版_資料番号」に統一。機種と資料の対応表・収録文書一覧を追加",
        "02": "GM3200 取扱説明書を MAN_J 版に一本化(GM3200-MANUAL.pdf は 223 ページが文字抽出不可のため除外)。バージョンアップ手順書(交換編・FTP編)をシート名の出典タグ付きテキストに変換。文字を抽出できていない資料・ブロックを除外",
        "03": "H-LX40-SFP・H-SX-SFP/H-LX-SFP の仕様書をナレッジ01から移動。SFP+・CFP2 の仕様書を追加。重複していた H-BX120-SFP 仕様書を整理。機器仕様一覧を全 25 シート・結合セル解決で作り直し。出典名を統一"}
for kn in DIR:
    open(OUT + DIR[kn] + "/00_更新履歴_%s.md" % DIR[kn][:-3], "w", encoding="utf-8", newline="\n").write(
        "# ナレッジ更新履歴: %s\n\n- 版5.0 / 2026-11-29 / %s\n- 版4.0 以前の履歴は旧ファイル(00_更新履歴)を参照\n" % (DIR[kn][:-3], HIST[kn]))

# ---------- 6. 集計 ----------
print("収録資料:", {kn: sum(1 for d in alld if d["kn"] == kn) for kn in DIR}, "計", len(alld))
print("扱い:", dict(collections.Counter(d["action"] for d in alld)))
print("新規 PDF の変換: 目次ページ %d、抽出不可ページ %d" % (convstat["目次"], convstat["抽出不可"]))
tot = 0
for kn in DIR:
    fs = sorted(os.listdir(OUT + DIR[kn])); print("##", DIR[kn], len(fs), "ファイル")
    for f in fs:
        t = open(OUT + DIR[kn] + "/" + f, encoding="utf-8").read(); nb = len(re.split(r"\n\n(?=【出典:)", t)); tot += nb
        print("   %-52s %7d字 %5d ブロック" % (f, len(t), nb))
print("総ブロック", tot)
