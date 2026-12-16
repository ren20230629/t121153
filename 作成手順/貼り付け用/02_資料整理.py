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
# 資料整理(Dify コードノード)
#   入力 : plan_json(前処理の結果) / r1〜r4(知識検索 1〜4 の結果)
#   出力 : context(LLM に渡す質問別の資料) / meta_json(質問別の出典一覧。回答整形で使用)
# 質問ごとに、型番・観点に合う検索結果だけを選び、別機種の資料や目次ページを除外する
# ============================================================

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


def main(plan_json: str, r1: list, r2: list, r3: list, r4: list) -> dict:
    try:
        plan = json.loads(plan_json or "{}")
    except Exception:
        plan = {}
    parts = plan.get("parts", [])
    results = [r1 or [], r2 or [], r3 or [], r4 or []]
    rag = [p for p in parts if p.get("type") == "rag"]
    budget = max(3000, 12000 // max(1, len(rag)))
    blocks, meta = [], []
    for qi, p in enumerate(rag, 1):
        text = nf(p.get("text", ""))
        models = p.get("models", [])
        nec_q = any(NEC_WORDS.search(m) for m in models)
        # 光モジュール同士の比較・前提確認の質問か(例: H-LX40-SFP と H-LX80-SFP の違い)
        module_cmp = len(models) >= 2 and all(is_module(m) for m in models)
        apr_q = any(APRESIA_WORDS.search(m) for m in models)
        cands, seen = [], set()
        for slot in p.get("slots", []):
            for rank, item in enumerate(results[slot] if slot < len(results) else []):
                src, page, body = src_of(item)
                key = (src, page, body[:80])
                if key in seen or not body.strip() or is_toc(body):
                    continue
                seen.add(key)
                hay = nf(src + " " + body).upper()
                score = 0.0
                hit_model = False
                for mdl in models:
                    if has_model(src, mdl):
                        score += 6
                        hit_model = True
                    elif series_hit(src, mdl):
                        score += 5          # 資料名は代表機種だが、この機種を対象に含むシリーズ資料
                        hit_model = True
                    elif has_model(body, mdl):
                        score += 3
                        hit_model = True
                topic = False
                for qpat, spat in TOPIC_SOURCES:
                    if re.search(qpat, text, re.I) and re.search(spat, src, re.I):
                        score += 3
                        topic = True
                # 「すべて列挙」「一覧」の質問: 一覧としてまとめたブロック(コマンド一覧、光モジュール一覧)を優先する
                if re.search(r"すべて|全て|全部|一覧|列挙", text) and "一覧" in (page or "") + src:
                    score += 6
                for t in CORE_TERMS:
                    if t.upper() in text.upper() and t.upper() in hay:
                        score += 1.5
                for tok in re.findall(r"[a-z][a-z0-9\-]{3,}|\d+\.\d+\.\d+|Ver\.?\s?\d[\d.]+", text):
                    if nf(tok).upper() in hay:
                        score += 2
                # 質問中の CLI コマンド(例: configure linecard lh-port ...)が引数を挟んでそのまま現れる資料を優先
                for phrase in re.findall(r"(?:[a-z][a-z0-9\-]*\s+){2,}[a-z][a-z0-9\-]*", text):
                    words = phrase.split()
                    pat = r"(?:\s+<[^>]+>)?\s+".join(re.escape(w) for w in words)
                    if re.search(pat, nf(body), re.I):
                        score += 8
                # 別メーカー装置の資料は除外(GM3200 の質問に XGMC の資料を使わない、など)
                if apr_q and not nec_q and NEC_WORDS.search(src) and not hit_model:
                    continue
                if nec_q and not apr_q and APRESIA_WORDS.search(src) and not hit_model and not topic:
                    continue
                # 別の光モジュールの仕様書(H-LX40-SFP の質問に H-LX80-SFP仕様書 など)は除外
                src_mods = [x.upper() for x in MODULE_IN_SRC.findall(nf(src))]
                if models and src_mods and not any(sm in nf(m).upper() or nf(m).upper() in sm for sm in src_mods for m in models):
                    continue
                if models and not hit_model and not topic:
                    score -= 4
                # 光モジュール同士の比較: 伝送特性の表がある資料(モジュールの仕様書)を優先する
                if module_cmp and hit_model and not is_device_doc(src) and re.search(r"伝送特性|主要特性|送信波長|光送信レベル", nf(body)):
                    score += 2
                score -= rank * 0.3
                cands.append((score, src, page, body))
        latest = {}
        for c in cands:
            fam, ver = doc_version(c[1])
            if fam and ver > latest.get(fam, ()):
                latest[fam] = ver
        cands = [c for c in cands if doc_version(c[1])[0] is None or doc_version(c[1])[1] == latest[doc_version(c[1])[0]]]
        # リリースノート: なるべく最新版から答える。版の履歴・差分を聞く質問(「どのバージョンで」「Ver.A と Ver.B の違い」など)以外は、
        # 最新版のブロックを優先し、古い版のブロックのうち最新版に同じ内容(再掲された既知の問題など)があるものは使わない
        rn_multi = False
        if not p.get("history"):
            newest = {}
            for c in cands:
                fam, ver = rn_version(c[1])
                if fam and ver > newest.get(fam, ()):
                    newest[fam] = ver
            kept = []
            for c in cands:
                fam, ver = rn_version(c[1])
                if fam and ver == newest[fam]:
                    c = (c[0] + 4,) + c[1:]
                kept.append(c)
            tops = [c for c in kept if rn_version(c[1])[0] and rn_version(c[1])[1] == newest[rn_version(c[1])[0]]]
            best = {}
            for t in tops:
                best[rn_version(t[1])[0]] = max(best.get(rn_version(t[1])[0], -99), t[0] - 4)
            # 古い版のブロックを残すのは、機能追加・仕様変更の項目(のちの版でも有効な内容)で、最新版のどのブロックよりも質問に合い(点数が高く)、
            # 最新版に同じ内容が無いときだけ。古い版の「既知の問題」「修正」は、のちの版で直っていることがあるため使わない
            cands = [c for c in kept if c in tops or not rn_version(c[1])[0]
                     or (re.search(r"/ (機能追加|仕様変更) /", nf(c[3])[:200])
                         and c[0] > best[rn_version(c[1])[0]]
                         and not any(rn_version(t[1])[0] == rn_version(c[1])[0] and same_item(t[3], c[3]) for t in tops))]
        cands.sort(key=lambda x: -x[0])
        if module_cmp:
            # 装置の資料(XGMC-2016 の標準仕様書など)にも複数モジュールの値が載っているため、そのままだと装置の資料1件だけが
            # 根拠・出典になる。すべてのモジュールについて装置以外の資料に仕様(伝送特性の表など)が検索されていれば、装置の資料は使わない
            own = [c for c in cands if not is_device_doc(c[1])]
            spec = [c for c in own if re.search(r"伝送特性|主要特性|送信波長|光送信レベル", nf(c[3]))]
            if all(any(has_model(c[1], m) or has_model(c[3], m) for c in spec) for m in models):
                cands = own
        good = [c for c in cands if c[0] > -2][:4] or cands[:2]
        if len(models) >= 2:
            # 比較など複数型番の質問: 型番ごとに最上位の資料を必ず含める(片方の資料だけにならないように)
            # 資料名にその型番がある資料を優先し、無ければ本文にその型番があり資料名が別の型番でない資料を選ぶ
            must = []
            for m in models:
                others = [o for o in models if o != m]
                best = next((c for c in cands if has_model(c[1], m) or series_hit(c[1], m)), None) or \
                    next((c for c in cands if has_model(c[3], m) and not any(has_model(c[1], o) for o in others)), None)
                if best and best not in must:
                    must.append(best)
            good = (must + [c for c in good if c not in must])[:4]
        lines = ["## 【質問%d】%s" % (qi, p.get("llm_text") or p.get("text", ""))]
        if p.get("premise"):
            lines.append("(この質問は利用者の前提が正しいかの確認です。資料で確認できない前提は肯定せず、誤りは指摘してください)")
        if p.get("note"):
            lines.append("(補足: %s)" % p["note"])
        if p.get("hint"):
            lines.append("(回答の注意: %s)" % p["hint"])
        rn_vers = {rn_version(c[1]) for c in good if rn_version(c[1])[0]}
        if len(rn_vers) >= 2 and not p.get("history"):
            lines.append("(回答の注意: 版の異なるリリースノートが含まれています。最も新しい版の記載を優先して答え、古い版だけにある内容を使うときは「Ver.x.xx.xx のリリースノートでは」と版を明記してください)")
        used, srcs = 0, []
        for j, (sc, src, page, body) in enumerate(good, 1):
            room = min(1500, budget - used)
            if room < 300:
                break
            b = re.sub(r"【出典:[^】]*】", "", nf(body))
            b = re.sub(r"[ \t　]+", " ", b)
            b = re.sub(r"\s*\n\s*", "\n", b).strip()[:room]
            used += len(b)
            ref = (src + " " + page_label(page)).strip()
            lines.append("### 【資料%d-%d】出典: %s\n%s" % (qi, j, ref, b))
            # 資料名に型番がある資料はその型番の資料とみなす(本文で他の型番に触れていても、その型番の出典にはしない)
            in_src = [m for m in models if has_model(src, m) or series_hit(src, m)]
            srcs.append({"src": src, "page": page_label(page), "ref": ref, "excerpt": b[:1500],
                         "models": in_src or [m for m in models if has_model(body, m)],
                         "signed": ["%s|%s|%s" % g for g in SIGNED_RE.findall(nf(body))][:10]})
        if not srcs:
            lines.append("(該当する資料は検索されませんでした)")
        blocks.append("\n".join(lines))
        meta.append({"text": p.get("text", ""), "models": models, "sources": srcs})
    # 元の質問は渡さない(固定回答済みの部分まで LLM が番号を振り、【回答n】がずれるため)
    head = "## 質問数: %d(【回答1】〜【回答%d】をこの順で出力)" % (len(rag), len(rag))
    style = plan.get("style", "")
    if style:
        head += "\n(回答スタイルの指示: %s)" % style
    # 格納先一覧(エクセルを登録したナレッジ)を引くための検索語: LLM に渡した資料の資料名。5 件ずつ 2 つの検索に分ける
    names = list(dict.fromkeys(s["src"] for m in meta for s in m["sources"]))
    return {"context": head + "\n\n" + "\n\n".join(blocks), "meta_json": json.dumps(meta, ensure_ascii=False),
            "loc_q1": " ".join(names[:5]) or "格納先一覧", "loc_q2": " ".join(names[5:10]) or "格納先一覧"}
