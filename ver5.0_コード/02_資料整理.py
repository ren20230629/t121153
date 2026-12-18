import json
import re
try:
    import unicodedata
except Exception:  # サンドボックスで利用できない場合は全角英数記号のみ半角化する
    class unicodedata:
        @staticmethod
        def normalize(form, s):
            return "".join(chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else (" " if c == "\u3000" else c) for c in s)

# ============================================================
# 資料整理(Dify コードノード)  ver5.0
#   入力 : info_json(前処理の結果) / r1〜r3(知識検索 1〜3 の結果)
#   出力 : context(LLM に渡す質問と資料) / meta_json(渡した資料の出典一覧。回答整形で使用) / loc_q1・loc_q2(格納先を引く検索語)
# 検索結果を 1 つにまとめ、重複と目次ページを除き、質問に合いそうな順に並べて上位を LLM に渡す。
# 資料は除外しない(質問の型番と違う資料も、順位を下げるだけで残す)。除くのは次の 2 つだけ:
#   ・目次ページ  ・古い版のリリースノートのうち、最新版が検索されているもの(版の履歴・差分を聞く質問を除く)
# ============================================================

MAX_SOURCES = 6        # LLM に渡す資料の数
BUDGET = 9000          # LLM に渡す資料の合計文字数

NEC_WORDS = re.compile(r"GM3200|GM100|ME3200|ME100|GM1600|付録_GM3200", re.I)
APRESIA_WORDS = re.compile(r"XGMC|GMC-|CGMC|XGML|CGML|XGMU|XGMC2Ware|APRESIA|Apresia", re.I)
SRC_RE = re.compile(r"^\s*【出典:\s*(.+?)\s*(?:\|\s*(.+?))?\s*】")
# 資料名に型番が無い機種 → その機種が対象に含まれるシリーズ資料の代表型番(ナレッジの「機種と資料の対応表」と同じ内容)
# コマンドリファレンス・ログトラップ一覧・MIB仕様・リリースノートは、代表機種の名前の資料に同じシリーズの機種が記載されている
SERIES = {
    "XGMC-2001LDW": ["XGMC-2001L"], "XGMC-2101LDW-PSR": ["XGMC-2101X", "XGMC-2016"], "XGMC-2101LDW": ["XGMC-2101X", "XGMC-2016"],
    "XGMC-2101X-PSR": ["XGMC-2101X"], "GMC-2101": ["GMC-2001"], "GMC-2101-PSR": ["GMC-2001"], "GMC-2201": ["XGMC-2016"],
    "CGMC-2101LDW": ["XGMC-2016"],
    # ラインカード・管理モジュール: 集合型 XGMC-2016 の資料(コマンド・ログ・MIB・リリースノート)に記載されている
    "CGML-2001VLT": ["XGMC-2016"], "CGML-2001VLT-P": ["XGMC-2016"], "CGML-2101LDW": ["XGMC-2016"], "CGML-2101LDW2": ["XGMC-2016"],
    "XGML-2001L": ["XGMC-2016"], "XGML-2001LDW": ["XGMC-2016"], "XGML-2001VLT": ["XGMC-2016"], "XGML-2001VLT2": ["XGMC-2016"],
    "XGML-2001X": ["XGMC-2016"], "XGML-2101X": ["XGMC-2016"], "XGML-2101LDW": ["XGMC-2016"], "XGML-2101LX": ["XGMC-2016"],
    "X2L-G2001": ["XGMC-2016"], "X2L-G2201": ["XGMC-2016"], "XGAL-2002PB": ["XGMC-2016"], "XGAL-2102PB": ["XGMC-2016"],
    "XGMU-SNMP": ["XGMC-2016"],
}
SERIES_KIND_RE = re.compile(r"コマンドリファレンス|ログ・トラップ|ログトラップ|MIB仕様|リリースノート|CommandReference|LogTrap|MibSpec|ReleaseNote", re.I)
MODULE_IN_SRC = re.compile(r"(?<![A-Z0-9])(?:H-)?[A-Z]{2,3}\d{0,3}-(?:SFP|XFP)(?![A-Z0-9])", re.I)
CMDREF_RE = re.compile(r"CommandReference|コマンドリファレンス", re.I)
SRC_MODEL_RE = re.compile(r"(?:XGMC|CGMC|XGML|CGML|GMC)-?\d{4}[A-Z]*", re.I)
SIGNED_RE = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*[〜~～]\s*\+(\d+(?:\.\d+)?)\s*(dBm|dB)")
TOPIC_SOURCES = [
    (r"交換編", r"交換編"),
    (r"FTP編", r"FTP編"),
    (r"SEND|ATT|アッテネーター|光出力", r"SEND発生時"),
    (r"機器仕様一覧", r"機器仕様一覧"),
    (r"手順書|交換編|FTP編|バージョンアップ", r"手順書|CTRL盤|ファームウェア"),
    (r"XFP|SFP|光モジュール|トランシーバ", r"Transceiver_list|トランシーバ対応表|光モジュール一覧|SP61-|仕様書|SFP|XFP"),
    (r"リリース|Ver|バージョン", r"Release|リリース|差分"),
    (r"不具合|既知の問題|既知問題|制限事項|機能追加|仕様変更", r"リリースノート|ReleaseNote"),
]
CORE_TERMS = [
    "皮相電力", "消費電力", "質量", "重量", "寸法", "送信波長", "受信波長", "波長", "光送信レベル", "光受信レベル",
    "伝送距離", "ログ", "状態", "交換", "制御盤", "CTRL", "盤", "ラインカード", "MIB", "SEND", "ATT", "アッテネーター",
    "障害", "トラブル", "XFP", "SFP", "手順", "リリース", "コマンド", "警報転送", "S6", "S7", "community", "コミュニティ",
    "ファームウェア", "ダウンロード", "Multicast", "tech-support", "diagnosis", "10G_PKG", "削除", "追加",
]


def nf(s):
    return unicodedata.normalize("NFKC", s or "")


def src_of(item):
    content = item.get("content", "") if isinstance(item, dict) else str(item)
    m = SRC_RE.match(content)
    if m:
        return m.group(1).strip(), (m.group(2) or "").strip(), content[m.end():]
    title = ""
    if isinstance(item, dict):
        title = item.get("title") or (item.get("metadata") or {}).get("document_name") or ""
    return title.strip() or "(資料名不明)", "", content


def page_label(page):
    p = re.sub(r"\(続き\d+\)", "", page or "").strip()
    m = re.match(r"(\d+)ページ", p)
    if m:
        return "p." + m.group(1)
    return p


def is_toc(body):
    b = nf(body)
    return "本文なし" in b or len(re.findall(r"[・.·…‥]{8,}", b)) >= 2 or len(re.findall(r"\.{4,}\s*\d", b)) >= 3


def doc_version(src):
    """コマンドリファレンスの(装置, 版)を返す。同じ装置の旧版は、最新版が検索されていれば使わない"""
    if not CMDREF_RE.search(src):
        return None, None
    m = SRC_MODEL_RE.search(src)
    v = re.search(r"Ver\.?(\d+)\.(\d+)(?:\.(\d+))?", src) or re.match(r"(\d+)\.(\d+)\.(\d+)-", src)
    if not m or not v:
        return None, None
    return m.group(0).upper().replace("-", ""), tuple(int(x or 0) for x in v.groups())


def rn_version(src):
    """リリースノートの(系統, 版)を返す。例: XGMC-2016_リリースノート_Ver.1.05.49_… → ("XGMC2016", (1, 5, 49))"""
    if not re.search(r"リリースノート|ReleaseNote", src, re.I):
        return None, None
    m = SRC_MODEL_RE.search(src)
    v = re.search(r"Ver\.?(\d+)\.(\d+)(?:\.(\d+))?", src)
    if not m or not v:
        return None, None
    return m.group(0).upper().replace("-", ""), tuple(int(x or 0) for x in v.groups())


def same_item(a, b):
    """2 つのブロックがほぼ同じ内容か(既知の問題は版が変わっても同じ文面で再掲される)。項目番号と版の行を除いた行の一致率で判定"""
    def ls(t):
        return {re.sub(r"\s+", "", l) for l in nf(t).split("\n")[1:] if len(l.strip()) >= 8 and not re.match(r"\s*(関連|発生バージョン)", l)}
    x, y = ls(a), ls(b)
    return bool(x and y) and len(x & y) >= 0.6 * min(len(x), len(y))


def is_module(model):
    """光モジュールの型番か(SFP・XFP・QSFP・CFP を含む型番)"""
    return bool(re.search(r"SFP|XFP|QSFP|CFP", nf(model), re.I))


def is_device_doc(src):
    """装置(メディアコンバーター本体)の資料か。資料名に装置の型番・シリーズ名がある資料を装置の資料とみなす"""
    return bool(NEC_WORDS.search(src) or APRESIA_WORDS.search(src) or SRC_MODEL_RE.search(src))


def model_variants(model):
    m = nf(model).upper()
    return {m, m.replace("-", ""), m.replace("-", " ")}


def has_model(text, model):
    """型番が語として含まれるか(GMC-2001 が XGMC-2001L に、XGMC-2001L が XGMC-2001LDW に部分一致しないようにする)"""
    t = re.sub(r"[‐‑‒–—―−]", "-", nf(text)).upper()
    return any(re.search(r"(?<![A-Z0-9])%s(?![A-Z0-9])" % re.escape(v), t) for v in model_variants(model))


def series_hit(src, model):
    """資料名がその機種のシリーズ資料(コマンド・ログ・MIB・リリースノート)か"""
    return bool(SERIES_KIND_RE.search(src)) and any(has_model(src, s) for s in SERIES.get(nf(model).upper(), []))


def main(info_json: str, r1: list, r2: list, r3: list) -> dict:
    try:
        info = json.loads(info_json or "{}")
    except Exception:
        info = {}
    text = nf(info.get("question", ""))
    models = info.get("models", [])
    cands, seen = [], {}
    for li, res in enumerate([r1 or [], r2 or [], r3 or []]):
        for rank, item in enumerate(res):
            src, page, body = src_of(item)
            if not body.strip() or is_toc(body):
                continue
            key = (src, page, body[:80])
            # 検索の順位を基本の点にする(検索 1 = 質問全体の検索を少し重く見る)。複数の検索に出た資料は加点する
            base = (8 if li == 0 else 7) - rank * 0.7
            if key in seen:
                cands[seen[key]][0] += 1.5
                continue
            score = base
            hit = False
            for mdl in models:
                if has_model(src, mdl):
                    score += 4; hit = True
                elif series_hit(src, mdl):
                    score += 3; hit = True
                elif has_model(body, mdl):
                    score += 2; hit = True
            if models and not hit:
                score -= 2                      # 質問の型番が出てこない資料は順位を下げる(除外はしない)
            for qpat, spat in TOPIC_SOURCES:
                if re.search(qpat, text, re.I) and re.search(spat, src, re.I):
                    score += 2
            if re.search(r"すべて|全て|全部|一覧|列挙", text) and "一覧" in (page or "") + src:
                score += 4
            seen[key] = len(cands)
            cands.append([score, src, page, body])
    cands = [tuple(c) for c in cands]
    # リリースノート: 版の履歴・差分を聞く質問以外は、検索された中で最も新しい版を優先する
    if not info.get("history"):
        newest = {}
        for c in cands:
            fam, ver = rn_version(c[1])
            if fam and ver > newest.get(fam, ()):
                newest[fam] = ver
        kept = [((c[0] + 3,) + c[1:]) if rn_version(c[1])[0] and rn_version(c[1])[1] == newest[rn_version(c[1])[0]] else c for c in cands]
        tops = [c for c in kept if rn_version(c[1])[0] and rn_version(c[1])[1] == newest[rn_version(c[1])[0]]]
        best = {}
        for t in tops:
            best[rn_version(t[1])[0]] = max(best.get(rn_version(t[1])[0], -99), t[0] - 3)
        # 古い版を残すのは、機能追加・仕様変更の項目で、最新版のどのブロックよりも上位にあり、最新版に同じ内容が無いときだけ
        cands = [c for c in kept if c in tops or not rn_version(c[1])[0]
                 or (re.search(r"/ (機能追加|仕様変更) /", nf(c[3])[:200]) and c[0] > best[rn_version(c[1])[0]]
                     and not any(rn_version(t[1])[0] == rn_version(c[1])[0] and same_item(t[3], c[3]) for t in tops))]
    # コマンドリファレンス: 同じ装置の旧版は、新しい版が検索されていれば使わない
    latest = {}
    for c in cands:
        fam, ver = doc_version(c[1])
        if fam and ver > latest.get(fam, ()):
            latest[fam] = ver
    cands = [c for c in cands if doc_version(c[1])[0] is None or doc_version(c[1])[1] == latest[doc_version(c[1])[0]]]
    cands.sort(key=lambda x: -x[0])
    good = cands[:MAX_SOURCES]
    # 型番が 2 つ以上ある質問: 型番ごとに少なくとも 1 つの資料を入れる
    for m in models[:3]:
        if not any(has_model(c[1], m) or series_hit(c[1], m) or has_model(c[3], m) for c in good):
            alt = next((c for c in cands if has_model(c[1], m) or series_hit(c[1], m) or has_model(c[3], m)), None)
            if alt:
                good = good[:MAX_SOURCES - 1] + [alt]
    lines = ["## 質問", info.get("question", "")]
    for h in info.get("hints", []):
        lines.append("(補足: %s)" % h)
    rn_vers = {rn_version(c[1]) for c in good if rn_version(c[1])[0]}
    if len(rn_vers) >= 2 and not info.get("history"):
        lines.append("(補足: 版の異なるリリースノートが含まれています。最も新しい版の記載を優先し、古い版だけにある内容を使うときは「Ver.x.xx.xx のリリースノートでは」と版を明記してください)")
    lines.append("")
    lines.append("## 資料")
    used, srcs = 0, []
    for j, (sc, src, page, body) in enumerate(good, 1):
        room = min(1500, BUDGET - used)
        if room < 300:
            break
        b = re.sub(r"【出典:[^】]*】", "", nf(body))
        b = re.sub(r"[ \t　]+", " ", b)
        b = re.sub(r"\s*\n\s*", "\n", b).strip()[:room]
        used += len(b)
        ref = (src + " " + page_label(page)).strip()
        lines.append("### 【資料%d】出典: %s\n%s" % (j, ref, b))
        in_src = [m for m in models if has_model(src, m) or series_hit(src, m)]
        srcs.append({"src": src, "page": page_label(page), "ref": ref, "excerpt": b[:1500],
                     "models": in_src or [m for m in models if has_model(body, m)],
                     "signed": ["%s|%s|%s" % g for g in SIGNED_RE.findall(nf(body))][:10]})
    if not srcs:
        lines.append("(該当する資料は検索されませんでした)")
    names = list(dict.fromkeys(s["src"] for s in srcs))
    return {"context": "\n".join(lines), "meta_json": json.dumps({"models": models, "sources": srcs}, ensure_ascii=False),
            "loc_q1": " ".join(names[:5]) or "格納先一覧", "loc_q2": " ".join(names[5:10]) or "格納先一覧"}
