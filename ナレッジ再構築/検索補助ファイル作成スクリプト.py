# 検索補助ファイル(一覧と資料の案内)を作る。元資料の数値・手順は書き写さず、「何がどの資料のどこにあるか」だけを持たせる
import re, os, sys, csv, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmdlist
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
O = S + "/k5/ナレッジ登録用_v5/"
cmdlist.O = O
MAX = 560
def pack(tag, lead, lines, cont="(続き)"):
    """行のリストを MAX 字以下のブロックに分ける。各ブロックの先頭に出典タグと説明文を付ける"""
    blocks, cur = [], []
    for ln in lines:
        if cur and sum(len(x) + 1 for x in cur) + len(ln) > MAX:
            blocks.append(cur); cur = []
        cur.append(ln)
    if cur: blocks.append(cur)
    return ["%s\n%s%s\n%s" % (tag(i, len(blocks)), lead, cont if i else "", "\n".join(b)) for i, b in enumerate(blocks)]

SERIES = {"XGMC-2016": "XGMC-2016 シリーズ(集合型 XGMC-2016 と、その管理モジュールから操作するラインカード・リモートユニット。GMC-2201、XGMC-2101X-PSR、XGMC-2101LDW-PSR、GMC-2101、CGMC-2101LDW を含む)",
          "XGMC-2001L": "XGMC-2001L シリーズ(XGMC-2001L、XGMC-2001LDW)", "XGMC-2101X": "XGMC-2101X-PSR シリーズ(XGMC-2101X-PSR、XGMC-2101LDW-PSR)",
          "GMC-2001": "GMC-2001 シリーズ(GMC-2001、GMC-2101、GMC-2101-PSR)", "CGMC-2101LDW": "CGMC-2101LDW"}
# ---------- 1. コマンド一覧(APRESIA) ----------
out, stat = ["# コマンド一覧(アプレシア製メディアコンバーター)\n\nコマンドリファレンスに記載されているコマンドを、章ごとに一覧にしたものです。各コマンドの構文・初期設定・表示例は、出典のコマンドリファレンスの該当ページを参照してください。"], []
for name, pages in cmdlist.load("01_APRESIA_MC_v5/01-1_*.txt").items():
    secs = cmdlist.apresia(pages)
    model = name.split("_")[0]; ver = re.search(r"Ver\.[\d.]+", name).group(0)
    # 章タイトル(「7. 日時設定」のような見出し)を本文から拾う
    title = {}
    for p, parts in pages.items():
        for l in "\n".join(parts).split("\n")[:6]:
            m = re.match(r"^\s*(\d{1,2})\.\s+(\S.{1,40}?)\s*$", l)
            if m and not re.search(r"\d/\d", l): title.setdefault(m.group(1), m.group(2))
    chap = collections.OrderedDict()
    for p, no, t, first, cmds in secs: chap.setdefault(no.split(".")[0], []).append((p, no, t, cmds))
    ncmd = sum(len(c) for x in secs for c in [x[4]])
    stat.append((name, len(secs), ncmd))
    lines = ["%s章 %s(%d〜%dページ、コマンド %d 件)" % (c, title.get(c) or v[0][2], v[0][0], v[-1][0], sum(len(x[3]) for x in v)) for c, v in chap.items()]
    out += pack(lambda i, n: "【出典: %s | コマンド一覧(章構成)】" % name,
                "%s で使用できるコマンドの一覧(章構成)。コマンドリファレンス %s には %d 章・%d 件のコマンドが記載されています。すべてのコマンドは、下の章ごとの一覧と各ページを参照してください。" % (SERIES.get(model, model), ver, len(chap), ncmd), lines)
    for c, v in chap.items():
        lines = ["%s %s(p.%d): %s" % (no, t, p, " / ".join(cmds)) for p, no, t, cmds in v]
        out += pack(lambda i, n, c=c, v=v: "【出典: %s | コマンド一覧 %s章(%d〜%dページ)】" % (name, c, v[0][0], v[-1][0]),
                    "%s のコマンド一覧。%s章 %s。" % (SERIES.get(model, model), c, title.get(c) or v[0][2]), lines)
open(O + "01_APRESIA_MC_v5/00_補足_コマンド一覧(APRESIA).md", "w", encoding="utf-8", newline="\n").write("\n\n".join(out) + "\n")
n1 = len(out)
# ---------- 2. コマンド一覧(GM3200) ----------
src = "GM3200_取扱説明書_MAN_J版_付録.pdf"
pages = cmdlist.load("02_NEC_GM3200_v5/02-2_*.txt")[src]
items = []
for p, parts in pages.items():
    for l in "\n".join(parts).split("\n"):
        m = re.match(r"^\s*\[([A-Z]-\d+)\]\s+(.+?)\s+[（(](.+?)[)）]\s*(Ver\.?\s*\d+)?\s*$", l)
        if m and (m.group(1), p) not in [(x[0], x[1]) for x in items] and m.group(1) not in [x[0] for x in items]:
            items.append((m.group(1), p, re.sub(r"\s+", " ", m.group(2)), m.group(3), m.group(4) or ""))
out2 = ["# コマンド一覧(GM3200)\n\nGM3200 取扱説明書の付録「CLIコマンドリファレンス」に記載されているコマンドの一覧です。入力形式・パラメータ・表示例は、出典の該当ページを参照してください。"]
out2 += pack(lambda i, n: "【出典: %s | コマンド一覧(%d〜%dページ)】" % (src, items[0][1], items[-1][1]),
             "GM3200 で使用できる CLI コマンドの一覧(取扱説明書 付録1 CLIコマンドリファレンス、%d 件)。" % len(items),
             ["[%s] %s(%s%s、p.%d)" % (i, c, k, "、" + v if v else "", p) for i, p, c, k, v in items])
open(O + "02_NEC_GM3200_v5/00_補足_コマンド一覧(GM3200).md", "w", encoding="utf-8", newline="\n").write("\n\n".join(out2) + "\n")
# ---------- 3. 光モジュール一覧 ----------
rows = [r for r in csv.reader(open(S + "/work/出典名対応表_v4→v5.csv", encoding="utf-8-sig")) if r[0] == "03" and "03-1_" in r[5]]
grp = collections.OrderedDict([("SFP(1G)", []), ("SFP+(10G)", []), ("XFP(10G)", []), ("QSFP28(100G)", []), ("CFP2・CFP4(100G)", [])])
for r in rows:
    n = r[1]; model = n.split("_標準仕様書")[0] if "_標準仕様書" in n else n.rsplit(".", 1)[0]
    if "適合トランシーバ" in n: continue
    key = "SFP+(10G)" if "SFP+" in n else "XFP(10G)" if "XFP" in n else "QSFP28(100G)" if "QSFP28" in n else "CFP2・CFP4(100G)" if "CFP" in n else "SFP(1G)"
    grp[key].append("%s: %s" % (model, n))
me = "00_補足_光モジュール一覧(03_Optical_Module_Common).md"
out3 = ["# 光モジュール一覧\n\n仕様書を登録している光モジュールの一覧です。送信波長・光送信レベルなどの値は、各モジュールの仕様書を参照してください。"]
tot = sum(len(v) for v in grp.values())
out3.append("【出典: %s | 全体】\n登録されている光モジュール(SFP・SFP+・XFP・QSFP28・CFP)の仕様書は %d 件です。種類ごとの件数: %s。各装置で使用できるトランシーバーの対応は「適合トランシーバ対応表_TD61-3449F.pdf」、装置ごとのモジュールと光規格値は「機器仕様一覧 のコピー.xlsx」のシート「付録（機器仕様）」を参照してください。" % (me, tot, "、".join("%s %d 件" % (k, len(v)) for k, v in grp.items())))
for k, v in grp.items():
    out3 += pack(lambda i, n, k=k: "【出典: %s | %s】" % (me, k), "登録されている %s の光モジュールと仕様書の一覧(%d 件)。型番: 仕様書の出典名。" % (k, len(v)), sorted(v))
open(O + "03_Optical_Module_Common_v5/" + me, "w", encoding="utf-8", newline="\n").write("\n\n".join(out3) + "\n")
print("コマンド一覧(APRESIA):", n1, "ブロック", stat)
print("コマンド一覧(GM3200):", len(items), "件", len(out2), "ブロック /", items[:3])
print("光モジュール一覧:", {k: len(v) for k, v in grp.items()}, len(out3), "ブロック")
