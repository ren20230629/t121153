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
# 前処理(Dify コードノード)  ver5.0
#   入力 : query(利用者の入力) / last_model(直前の話題の型番)
#   出力 : question(整えた質問文) / q1〜q3(検索語) / info_json(資料整理に渡す情報) / new_last_model
# 質問は弾かない。型番の確認・聞き返し・用途外の判定はしない。
# ここで行うのは、検索に当たりやすくするための補助だけ:
#   ・全角/半角、ハイフンの表記ゆれをそろえる  ・質問中の型番を拾う(無ければ直前の話題の型番を使う)
#   ・言い換えの語(重さ → 質量 など)と、シリーズ資料の代表型番を検索語に加える
#   ・型番が 2 つ以上ある質問、文が 2 つ以上ある質問は、分けた検索語も作る
# ============================================================

# ---- 登録資料に記載のある型番(ナレッジ 01/02/03 の資料名・本文から抽出) ----
APRESIA = [
    "XGMC-2016", "XGMC-2116", "XGMC-2001L", "XGMC-2001LDW", "XGMC-2101X", "XGMC-2101X-PSR",
    "XGMC-2101LDW", "XGMC-2101LDW-PSR", "GMC-2001", "GMC-2101", "GMC-2101-PSR", "GMC-2201",
    "CGMC-2101LDW", "CGMC-2101LDW2", "CGML-2001VLT", "CGML-2001VLT-P", "CGML-2101LDW", "CGML-2101LDW2", "XGML-2001L", "XGML-2001LDW",
    "XGML-2001VLT", "XGML-2001VLT2", "XGML-2001X", "XGML-2101X", "XGML-2101LDW", "XGML-2101LX",
    "X2L-G2001", "X2L-G2201", "XGAL-2002PB", "XGAL-2102PB", "XGMU-SNMP",
    "OPL-3002CW", "OPL-3008DW", "OPL-3016DW", "OPL-3104DW", "OPL-3108DW", "OPL-4008DW", "OPL-5008DW",
    "OPX-3016DW", "OPX-4140DW", "PSU-850-AC", "PSU-850-DC48V",
]
NEC = [
    "GM3200", "ME3200", "GM100", "ME100", "GM100X-R", "GM100TR-R", "GM100T-R", "GM100X-R201",
    "GM100T-R201", "GM100X", "GM100TR", "GM100T", "ME100R", "ME100-R", "ME100R1", "ME100-R1", "ME100R-201",
]
MODULES = [
    "H-LX40-SFP", "H-LX80-SFP", "H-SX-SFP", "H-LX-SFP", "H-SX-SFP-A", "H-T-SFP", "BX80-SFP",
    "H-BX80-SFP", "H-BX120-SFP", "H-BX80A-SFP", "H-BX20-SFP", "H-BX40-SFP", "H-BX60-SFP", "H-DW-SFP",
    "H-DW-SFP-A", "LR-XFP", "H-LR-XFP", "H-SR-XFP", "H-ER-XFP", "H-DW-XFP", "A-EDFA_BP-XFP",
    "A-EDFA_PP-XFP", "10G-LR-SFP+", "10G-SR-SFP+", "H-LR4-QSFP28", "H-SR4-QSFP28", "QSFP28-100G-LR4",
    "H-LR4-CFP4", "H-DW-CFP2", "HTR6534BNR", "H-LR-SFP+A", "H-LR-SFP+I", "H-LR-SFP+", "H-SR-SFP+A", "H-SR-SFP+", "H-10T-SFP+",
    "H-BR60-SFP+D", "H-BR60-SFP+U", "H-BR60-SFP", "H-BR40A-SFP+D", "H-BR40A-SFP+U", "H-BR40A-SFP",
    "H-BX40-D", "H-BX40-U", "H-BX80-D", "H-BX80-U", "H-BX80A-D1", "H-BX80A-U1",
    "H-BX120-D", "H-BX120-U", "H-BX60-D", "H-BX60-U", "H-LX80", "H-DW2-CFP2",
    "NLPHQSFP28-ZR4", "FOG8821-CE1", "FOG8821-TE1", "FOG8841-CE1", "FOG8841-TE1",
    "FOG8881-CE1", "FOG8881-TE1", "TR-DX12B-M00", "TR-DX33B-M00", "A-EDFA/PP-XFP",
]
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
# リリースノートの最新版(系統の代表型番 → 版)。新しい版のリリースノートを登録したら、ここも書き換える
LATEST_RN = {"XGMC-2016": "1.05.49", "GMC-2001": "1.05.11", "XGMC-2001L": "1.05.11", "XGMC-2101X": "1.05.36"}
FAMILIES = ["XGMC", "GMC", "CGMC", "XGML", "CGML", "APRESIA", "GM3200シリーズ", "XGMCシリーズ"]
KNOWN = {m.upper(): m for m in APRESIA + NEC + MODULES}
MODULE_SET = {m.upper() for m in MODULES}
NEC_SET = {m.upper() for m in NEC}

# 型番の数字部分 → 候補(「2001の仕様」のような曖昧入力の聞き返し用)
DIGIT_INDEX = {}
for _m in APRESIA + NEC:
    for _d in re.findall(r"\d{3,4}", _m):
        DIGIT_INDEX.setdefault(_d, [])
        if _m not in DIGIT_INDEX[_d]:
            DIGIT_INDEX[_d].append(_m)

# ---- 日本語の誤変換・脱字(よくある誤り → 正しい語) ----
TYPO = {
    "商品電力": "消費電力", "消費電略": "消費電力", "消費電カ": "消費電力", "交感": "交換", "交歓": "交換",
    "波調": "波長", "破長": "波長", "仕用": "仕様", "使用書": "仕様書", "確忍": "確認", "状体": "状態",
    "手准": "手順", "質料": "質量", "設定置": "設定値",
}
KATAKANA_TERMS = [
    "コマンド", "レベル", "モジュール", "ファームウェア", "バージョン", "アラーム", "インタフェース",
    "インターフェース", "ポート", "ラインカード", "マニュアル", "アッテネーター", "トランシーバー",
    "リリースノート", "ログイン", "パスワード", "メンテナンス", "スイッチ", "ケーブル", "コンソール",
]
KATAKANA_OK = set(KATAKANA_TERMS) | {
    "ログ", "カード", "ファン", "ユニット", "レーザ", "レーザー", "ページ", "ファイル", "アップ", "ダウン",
    "リンク", "パス", "スルー", "シート", "エラー", "フレーム", "テスト", "ループ", "リモート", "ローカル",
    "ユーザー", "ユーザ", "グリッド", "アンプ", "パワー", "モニター", "ダウンロード", "アップロード",
    "リブート", "トラップ", "ツリー", "フロー", "シリーズ", "メディアコンバーター", "メディアコンバータ",
    "ネットワーク", "サーバー", "サーバ", "コンフィグ", "ステータス", "サポート", "コミュニティ",
    "コミュニティー", "クラウド", "ラック", "フル", "セット", "タイプ", "サイズ", "カタログ", "ライン",
    "アップ", "チューナブル", "チューナーブル", "ブースター", "モード", "データ", "システム", "プロンプト",
}

ASPECTS = [
    # (正規表現, 検索用の追加キーワード)
    (r"皮相電力", "皮相電力 VA 消費電力 標準仕様書"),
    (r"消費電力|電力|power consumption|power", "消費電力 最大消費電力 主要諸元 標準仕様書"),
    (r"質量|重量|重さ|weight|mass", "質量 概算質量 重量 kg 主要諸元"),
    (r"寸法|サイズ", "寸法 外形寸法 mm"),
    (r"送信波長|波長|wavelength", "送信波長 nm 伝送特性"),
    (r"光規格値|光規格", "光規格値 受信 送信 dBm 波長 機器仕様一覧 コネクタ モジュール"),
    (r"光送信レベル|送信レベル|光レベル|光出力", "光送信レベル 光受信レベル dBm 伝送特性"),
    (r"伝送距離|距離", "伝送距離 光送信レベル 光受信レベル"),
    (r"ログ|log", "ログ show log"),
    (r"状態|ステータス|status", "状態 表示 show status show diagnosis 運用状態"),
    (r"CTRL盤|制御盤", "制御盤 CTRL盤 CTRL1"),
    (r"交換", "交換 挿入 抜去 MNT スイッチ PKGの追加・削除・交換"),
    (r"盤の種類|実装できる盤|装置構成|実装できるカード|カード|盤の構成", "実装 盤 CH盤 制御盤 電源盤 品名 構成"),
    (r"ラインカード", "ラインカード 搭載 スロット 標準仕様書"),
    (r"SEND", "SEND 暫定対処 ATT アッテネーター 光出力 tx-attenuator"),
    (r"ATT|アッテネーター|減衰", "ATT アッテネーター tx-attenuator SEND 暫定対処"),
    (r"MIB", "MIB MIBツリー MIB仕様"),
    (r"障害|切り分け|トラブル", "障害対策 トラブルシュート 保守 LED"),
    (r"XFP", "XFP 対応XFP型式 H-LR-XFP H-SR-XFP H-ER-XFP"),
    (r"SFP", "SFP SFPモジュール 光トランシーバ"),
    (r"手順書|交換編|FTP編", "GM3200ファームウェア 更新手順 CTRL盤交換 バージョンアップ手順書"),
    (r"機器仕様一覧", "機器仕様一覧 付録(機器仕様) 装置名 消費電力 光規格値"),
    (r"リリースノート|バージョン|Ver|ver", "リリース情報 機能追加 機能 Ver リリースノート"),
    (r"ファームウェア|ダウンロード|download", "ファームウェア system-download ダウンロード"),
    (r"SNMP|コミュニティ", "SNMP community コミュニティー名 初期設定"),
    (r"警報転送|S6|S7", "警報転送 SEND RLDN S6 S7 リンクパススルー"),
    (r"違い|比較|差分", "概要 仕様 特長"),
    (r"コマンド|command", "コマンド 構文"),
    (r"(コマンド|command).*(すべて|全て|全部|一覧|列挙)|(すべて|全て|全部|一覧|列挙).*(コマンド|command)", "コマンド一覧 章構成"),
    (r"(SFP|XFP|光モジュール).*(すべて|全て|全部|一覧|列挙)|登録されている.*(SFP|XFP|光モジュール)", "光モジュール一覧 仕様書の一覧 登録されている"),
    (r"取扱説明書|取説|仕様書|資料", "取扱説明書 標準仕様書 マニュアル"),
]
DEVICE_ASPECT = (
    r"消費電力|電力|質量|重量|重さ|寸法|ポート|コマンド|ログ|状態|波長|伝送距離|距離|仕様|設定|手順|交換|LED|"
    r"アラーム|レベル|盤|カード|構成|MIB|規格|power|weight|command"
)
DOC_REF = r"機器仕様一覧|資料|手順書|仕様書|取扱説明書|取説|マニュアル|登録されている|一覧|どこに|何ページ"


def nfkc(s):
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"(?<=[A-Za-z0-9])[‐‑‒–—―−ー](?=[A-Za-z0-9])", "-", s)
    s = re.sub(r"\b(XGMC|CGMC|XGML|CGML|GMC|OPL|OPX)\s?(\d{4})", r"\1-\2", s, flags=re.I)
    s = re.sub(r"\b(GM|ME)-(\d{3,4})\b", r"\1\2", s, flags=re.I)
    return s.strip()


def dl(a, b):
    # Damerau-Levenshtein 距離(型番の誤り判定用)
    a, b = a.upper(), b.upper()
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            c = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_\-/+.])([A-Za-z0-9][A-Za-z0-9_\-/+]*[A-Za-z0-9+])")
DEVICE_LIKE = re.compile(r"^[A-Z]{1,5}-?\d{3,4}[A-Z0-9]*(?:[-/][A-Z0-9]+)*$")
MODULE_LIKE = re.compile(r"^[A-Z0-9][A-Z0-9_\-/]*-?(?:SFP\+?|SPF\+?|FSP\+?|XFP|XPF|FXP|QSFP28|CFP4|CFP2)(?:[-/+][A-Z0-9\-/+]+)?$")
IGNORE = re.compile(r"^(TD\d|SP\d|IEEE|RJ-?45|ITU|VER|V\d|CAT|FTL|FCL|FIM)", re.I)


def is_known(tok):
    u = tok.upper()
    if u in KNOWN:
        return KNOWN[u]
    # 既知の型番 + "-"/"/" 区切りの派生(例: XGMC-2101X-PSR、GM3200-CTRL1、H-LX40-SFP/R)
    for k in sorted(KNOWN, key=len, reverse=True):
        if u.startswith(k) and len(u) > len(k) and u[len(k)] in "-/+":
            return KNOWN[k] if k not in ("GM100", "ME100") else tok
    # GM100 系の派生型番(GM100X-R/L 等)
    if re.match(r"^GM100(X|T|TR|T_X)?(-R)?(\d{3})?(/[A-Z]+)?(-201)?$", u) or re.match(r"^ME100(R|-R)?\d?(-\d{3})?(/[A-Z]+)?(-201)?$", u):
        return tok
    return None


def extract_models(text):
    found = []
    for m in TOKEN_RE.finditer(text):
        tok = m.group(1).rstrip("/-")
        u = tok.upper()
        if IGNORE.match(u):
            continue
        if not (tok[0].isupper() or tok[0].isdigit()):
            continue
        known = is_known(tok)
        kind = "module" if (MODULE_LIKE.match(u) or u in MODULE_SET) else ("device" if DEVICE_LIKE.match(u) else None)
        if known:
            found.append({"tok": tok, "model": known, "valid": True, "pos": m.start(), "kind": kind or "device"})
        elif kind:
            found.append({"tok": tok, "model": tok, "valid": False, "pos": m.start(), "kind": kind})
    return found


def suggest(tok, kind):
    pool = MODULES if kind == "module" else APRESIA + ["GM3200", "ME3200", "GM100", "ME100"]
    scored = sorted(((dl(tok, c), c) for c in pool), key=lambda x: (x[0], len(x[1])))
    # 1文字違い(置換・脱字・余分・隣接入替え)のみを候補にする。離れた型番(GM5000→GM3200 等)は候補にしない
    out = [c for d, c in scored if d <= 1][:3]
    if not out and kind != "module":
        for dg in re.findall(r"\d{3,4}", tok):
            out += [c for c in DIGIT_INDEX.get(dg, []) if c not in out]
    return out[:3]


def aspects_for(text):
    extra = []
    for pat, kw in ASPECTS:
        if re.search(pat, text, flags=re.I):
            extra.append(kw)
    return extra


def english_to_japanese(text):
    if re.search(r"[ぁ-んァ-ヶ一-龥]", text):
        return text
    t = text
    rep = [
        (r"power consumption", "消費電力"), (r"apparent power", "皮相電力"), (r"weight|mass", "質量"),
        (r"wavelength", "送信波長"), (r"transmit(ting)? power|output power", "光送信レベル"),
        (r"commands?", "コマンド"), (r"logs?", "ログ"), (r"status|state", "状態"),
    ]
    found = [ja for pat, ja in rep if re.search(pat, t, flags=re.I)]
    models = [m["model"] for m in extract_models(t)]
    if found and models:
        return "%sの%sを教えてください" % ("と".join(models), "と".join(found))
    return text


HISTORY_RE = r"どのバージョン|何バージョン|どの版|いつから|バージョン(間)?の(違い|差分|変更)|差分|旧バージョン|以前のバージョン|過去のバージョン|履歴|追加された|変更された|修正された|削除|廃止"
RELEASE_RE = r"リリースノート|不具合|既知の問題|既知問題|制限事項|機能追加|仕様変更|サポートバージョン|バージョンアップ|追加された|修正された|変更された|サポートされ"


def squeeze(s):
    return re.sub(r"\s+", " ", s).strip()[:250]


def fix_case(text):
    """小文字で書かれた型番(xgmc-2016、h-lx40-sfp など)を、登録している表記に直す"""
    def rep(m):
        tok = m.group(1)
        known = is_known(tok.upper())
        return m.group(0).replace(tok, tok.upper() if known else tok)
    return TOKEN_RE.sub(rep, text)


def main(query: str, last_model: str) -> dict:
    text = english_to_japanese(fix_case(nfkc(query or "")))
    last_model = (last_model or "").strip()
    ms = extract_models(text)
    names = list(dict.fromkeys(m["model"] for m in ms if m["valid"]))
    unknown = list(dict.fromkeys(m["tok"] for m in ms if not m["valid"]))
    hints = []
    carried = ""
    if not names and not unknown and last_model:
        # 型番のない質問: 直前の話題の型番を検索の手がかりにする(聞き返さない)
        carried = last_model
        hints.append("質問に型番がありません。直前の話題は「%s」です。その続きの質問と読める場合は %s について答え、そう読めない場合は資料から分かる範囲で答えてください。" % (last_model, last_model))
    elif not names and not unknown:
        hints.append("質問に型番がありません。資料から分かる範囲で答え、どの装置・どの資料の内容かを回答の中で明記してください。装置によって内容が違う場合は、装置ごとに分けて示してください。")
    for tok in unknown:
        kind = next(m["kind"] for m in ms if m["tok"] == tok)
        cands = suggest(tok, kind)
        hints.append("質問の「%s」は、登録している型番の一覧にありません%s。資料に「%s」の記載があればそれを答え、無ければ記載が無いことを伝えたうえで、近い型番の内容を「%s ではなく ○○ の内容です」と断って示してください。"
                     % (tok, "(近い型番: %s)" % "、".join(cands) if cands else "", tok, tok))
    search_models = names or ([carried] if carried else [])
    asp = " ".join(aspects_for(text))
    history = bool(re.search(r"\d+\.\d{2}\.\d{2}", text)) or bool(re.search(HISTORY_RE, text))
    if re.search(r"最新", text) and not re.search(r"\d+\.\d{2}\.\d{2}", text):
        history = False
    release = bool(re.search(RELEASE_RE, text))
    if release and not history:
        for n in search_models or ["XGMC-2016"]:
            for fam in [n] + SERIES.get(n, []):
                if fam in LATEST_RN and LATEST_RN[fam] not in asp:
                    asp += " Ver.%s" % LATEST_RN[fam]
    if release and "リリースノート" not in asp:
        asp += " リリースノート"
    series = [s for n in search_models for s in SERIES.get(n, [])]
    extra = " ".join(dict.fromkeys(search_models + series))
    queries = [squeeze("%s %s %s" % (text, extra, asp))]
    if len(names) >= 2:
        # 比較など、型番が 2 つ以上ある質問: 型番ごとにも検索する
        queries += [squeeze("%s %s %s %s" % (n, " ".join(SERIES.get(n, [])), text, asp)) for n in names[:2]]
    else:
        # 文が 2 つ以上ある質問、「、」で質問を並べた入力: 文ごとにも検索する
        segs = [s.strip() for s in re.split(r"[。?？\n]+|、(?=[^、。]{8,}(?:教えて|ですか|ますか|は\?|とは))", text) if len(s.strip()) >= 6]
        if len(segs) >= 2:
            queries += [squeeze("%s %s %s" % (s, extra, " ".join(aspects_for(s)))) for s in segs[:2]]
    while len(queries) < 3:
        queries.append(queries[0])
    info = {"question": text, "models": search_models, "unknown": unknown, "hints": hints, "history": history}
    return {"question": text or "-", "q1": queries[0] or "-", "q2": queries[1] or "-", "q3": queries[2] or "-",
            "info_json": json.dumps(info, ensure_ascii=False), "new_last_model": (names[0] if names else last_model)}
