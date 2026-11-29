# 機器仕様一覧(Excel)を、ナレッジ登録用の出典タグ付きテキストに変換する
#   python3 kiki_conv.py 入力.xlsx 出力.txt [出典に書く元ファイル名]
# ・セル結合を解いて、結合セルの値をその範囲の全行・全列に当てはめる
# ・主表「付録(機器仕様)」は装置ごとに「諸元」「Remote/LH 側モジュールごとの光規格値と、その行の Local/USER 側」をブロックにする
# ・その他のシート(LED 表示、チェックシート、クラウド仕様一覧)は、見出し行を列名にして 1 項目 1 行の文章にする
import sys, re, openpyxl, warnings
warnings.filterwarnings("ignore")
BLOCK_MAX = 650
MAIN = "付録（機器仕様）"


def load(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    sheets = {}
    for ws in wb:
        own = {}
        for mr in ws.merged_cells.ranges:
            for r in range(mr.min_row, mr.max_row + 1):
                for c in range(mr.min_col, mr.max_col + 1):
                    own[(r, c)] = (mr.min_row, mr.min_col, mr.max_row, mr.max_col)
        sheets[ws.title] = (ws, own)
    return sheets


def txt(v):
    if v is None:
        return ""
    s = str(v).replace("\r", "")
    s = re.sub(r"[ \t　]*\n[ \t　]*", " ", s)      # セル内改行は空白にする
    return re.sub(r"[ \t]+", " ", s).strip()


def val(ws, own, r, c):
    """結合を解いた値"""
    m = own.get((r, c))
    return txt(ws.cell(m[0], m[1]).value if m else ws.cell(r, c).value)


def span(own, r, c):
    m = own.get((r, c))
    return (m[0], m[2]) if m else (r, r)


def alias(name):
    """「XGMC2016」のようなハイフンなしの表記に、資料で使われる表記を添える"""
    m = re.match(r"^(XGMC|CGMC|GMC|XGML|CGML)(\d{4}[A-Z]*)(.*)$", name)
    return "%s(別表記: %s-%s%s)" % (name, m.group(1), m.group(2), m.group(3)) if m else name


def kv(label, v, unit=""):
    if not v or v in ("-", "－", "―", "ー"):
        return ""
    if unit and re.search(r"\d", v) and not re.search(r"[A-Za-zぁ-んァ-ヶ一-龥%℃]\s*$", v):
        v = v + " " + unit
    return "%s=%s" % (label, v)


def join(parts, sep="、"):
    return sep.join(p for p in parts if p)


def main_sheet(ws, own, tag):
    blocks = []
    r = 6
    while r <= ws.max_row:
        a, b = span(own, r, 3)
        name = val(ws, own, r, 3)
        if not name:
            r = b + 1
            continue
        ctx = "装置名=%s(メーカ=%s、IF区分=%s)" % (alias(name), val(ws, own, r, 2) or "記載なし", val(ws, own, r, 1) or "記載なし")
        rows = range(a, b + 1)

        def dev(c, label, unit=""):
            vs = list(dict.fromkeys(val(ws, own, rr, c) for rr in rows))
            vs = [v for v in vs if v and v != "-"]
            return kv(label, " / ".join(vs), unit) if vs else ""
        spec = join([dev(16, "サイズ(W×H×D)", "mm"), dev(17, "電源冗長"), dev(18, "消費電力"), dev(19, "消費電流", "A"), dev(20, "重量"),
                     dev(21, "温度", "℃"), dev(22, "湿度", "%"), dev(23, "最大フレームサイズ", "Byte"), dev(24, "PM機能"), dev(25, "インバンド監視")])
        # Remote/LH 側: D 列の結合範囲が 1 つのモジュール。その範囲の行が、そのモジュールと同じ行に書かれた Local/USER 側
        lh, seen = [], set()
        for rr in rows:
            s = span(own, rr, 4)
            if s in seen:
                continue
            seen.add(s)
            mod = val(ws, own, rr, 4)
            lhtxt = join([kv("コネクタ(モジュール)", mod), kv("芯数", val(ws, own, rr, 5)),
                          kv("受信", val(ws, own, rr, 6), "dBm"), kv("受信波長", val(ws, own, rr, 7), "nm"),
                          kv("送信", val(ws, own, rr, 8), "dBm"), kv("送信波長", val(ws, own, rr, 9), "nm")])
            loc, lseen = [], set()
            for r2 in range(max(s[0], a), min(s[1], b) + 1):
                item = join([kv("対応IF", val(ws, own, r2, 10)), kv("ネゴシエーション", val(ws, own, r2, 11)), kv("コネクタ", val(ws, own, r2, 12)),
                             kv("受信", val(ws, own, r2, 13), "dBm"), kv("送信", val(ws, own, r2, 14), "dBm"), kv("波長", val(ws, own, r2, 15), "nm"),
                             kv("備考", val(ws, own, r2, 26)), kv("注記", val(ws, own, r2, 28))])
                if item and item not in lseen:
                    lseen.add(item)
                    loc.append(item)
            lh.append((mod, lhtxt, loc))
        mods = [m for m, _, _ in lh if m]
        head = "%sの仕様。" % ctx + (spec + "。" if spec else "")
        if mods:
            head += "Remote/LH 側のコネクタ(モジュール): %s。" % " / ".join(dict.fromkeys(mods))
        ifs = list(dict.fromkeys(val(ws, own, rr, 10) for rr in rows if val(ws, own, rr, 10) not in ("", "-")))
        if ifs:
            head += "Local/USER 側の対応IF: %s。" % " / ".join(ifs)
        blocks.append(tag + "\n" + head)
        for mod, lhtxt, loc in lh:
            if not lhtxt and not loc:
                continue
            s = "%sの光規格値。Remote/LH 側: %s。" % (ctx, lhtxt or "記載なし")
            if loc:
                s += "同じ行に記載の Local/USER 側: " + " ／ ".join("(%d) %s" % (i, x) if len(loc) > 1 else x for i, x in enumerate(loc, 1)) + "。"
            blocks.append(tag + "\n" + s)
        r = b + 1
    return blocks


HEADER_KEYS = ("ランプ表示", "判定項目", "帯域", "ＬＥＤ表示")


def other_sheet(title, ws, own, tag):
    """見出し行を探し、以降の行を「列名=値」で 1 項目 1 行にする。見出しの無い行はそのまま書く"""
    lines, header = [], None
    prev_key, cur = None, None
    for r in range(1, ws.max_row + 1):
        cells, seen = [], set()
        for c in range(1, ws.max_column + 1):
            m = own.get((r, c))
            anchor = (m[0], m[1]) if m else (r, c)
            if anchor in seen:
                continue
            seen.add(anchor)
            v = val(ws, own, r, c)
            if v:
                cells.append((m[1] if m else c, v, bool(m and m[0] < r)))
        if not cells:
            continue
        if any(v in HEADER_KEYS for _, v, _ in cells) and len(cells) >= 2:
            header = {c: v for c, v, _ in cells}
            prev_key = None
            continue
        if header and any(c in header for c, _, _ in cells):
            # 上の行から結合で続いている列(項目名など)が同じ行は、最後の列の値だけを前の行に足す
            fixed = tuple((c, v) for c, v, cont in cells if cont)
            fresh = [(c, v) for c, v, cont in cells if not cont]
            if not fresh:
                continue          # 上の行の結合セルが続いているだけの行(新しい値なし)
            if fixed and fixed == prev_key and cur is not None:
                lines[cur] += " ／ " + join(["%s" % v for c, v in fresh], "、")
            else:
                lines.append(join(["%s=%s" % (header.get(c, "備考"), v) for c, v, _ in cells if v != "□"]))
                cur = len(lines) - 1
            prev_key = tuple((c, v) for c, v, _ in cells if (c, v) not in fresh) or tuple((c, v) for c, v, _ in cells[:-1])
        else:
            ln = " ".join(v for _, v, cont in cells if not cont)
            if ln and (not lines or lines[-1] != ln):
                lines.append(ln)
            prev_key = None
    # ブロックに分ける(先頭にシートの題を付ける)
    blocks, cur = [], ""
    lead = "機器仕様一覧のシート「%s」。\n" % title.strip()
    for ln in lines:
        while len(ln) > BLOCK_MAX - 60:
            blocks.append(tag + "\n" + lead + ln[:BLOCK_MAX - 60]) if not cur else None
            if cur:
                blocks.append(tag + "\n" + lead + cur)
                cur = ""
                continue
            ln = ln[BLOCK_MAX - 60:]
        if cur and len(cur) + len(ln) + 1 > BLOCK_MAX - 60:
            blocks.append(tag + "\n" + lead + cur)
            cur = ln
        else:
            cur = (cur + "\n" + ln) if cur else ln
    if cur:
        blocks.append(tag + "\n" + lead + cur)
    return blocks


def convert(path, src):
    out, stat = [], []
    for title, (ws, own) in load(path).items():
        tag = "【出典: %s | シート「%s」】" % (src, title.strip())
        bl = main_sheet(ws, own, tag) if title == MAIN else other_sheet(title, ws, own, tag)
        stat.append((title, len(bl), len(getattr(ws, "_images", []))))
        out += bl
    return out, stat


if __name__ == "__main__":
    src = sys.argv[3] if len(sys.argv) > 3 else "機器仕様一覧 のコピー.xlsx"
    blocks, stat = convert(sys.argv[1], src)
    blocks = [re.sub(r"[ \t]+\n", "\n", b).strip() for b in blocks]
    open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n\n".join(blocks) + "\n")
    for t, n, im in stat:
        print("%-34s ブロック %3d%s" % (t, n, " (画像 %d 枚は変換対象外)" % im if im else ""))
    print("合計", len(blocks), "ブロック / 最長", max(len(b) for b in blocks), "字 /", sum(len(b) for b in blocks), "字")
