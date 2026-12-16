import json
import re

# ============================================================
# 回答整形(Dify コードノード)
#   入力 : text(LLM の出力) / plan_json / meta_json / prefix(前置きの注意書き)
#   出力 : answer(利用者に返す最終回答)
# ・思考タグ/英語の検討メモを除去 ・質問ごとの回答を元の順序で組み立て(固定回答の質問も合流)
# ・参照(元ファイル名+ページ)を検証し、欠けていれば検索ヒットの出典を機械的に付与
# ・LLM が空応答のときは検索ヒットの該当箇所を表示(空回答を返さない)
# ============================================================

NOT_FOUND = "登録資料に記載が見つかりませんでした。原本のマニュアルを確認してください。"
NF_RE = re.compile(r"記載が見つかりません|記載はありません|記載がありません|見つかりませんでした")
# バージョンの質問で、回答に参照(出典)を付けられない場合の回答
NO_RELATED = "関連記載なし(登録資料に該当する記載が見つかりませんでした。原本のマニュアル・リリースノートを確認してください。)"
ASK_VERSION_RE = re.compile(r"どのバージョン|どの版|何バージョン|バージョンはどれ|バージョンは何|いつ(から)?(追加|削除|廃止|変更)")
VERSION_Q_RE = re.compile(r"バージョン(?!アップ)|リリース|追加された|削除|廃止|\d+\.\d{2}\.\d{2}")  # 「バージョンアップ手順書」は対象外
UNSTATED_RE = re.compile(r"(明記|記載)(は|が|も)?(見つかりません|ありません|されていません|されておりません|無い|ない)|明記なし|記載なし")
VALUE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:dBm|dB|nm|W|VA|kg|mm|Gbps|Mbps|V|A|℃|ページ)|`|show |configure ")


def is_not_found(body):
    """「記載なし」だけの回答か。値やコマンドを答えたうえで「mWでの記載はありません」等と添えた回答は記載なしにしない"""
    b = (body or "").strip()
    if re.match(r"^(登録資料に)?(該当する)?(記載|情報)(が|は)(見つかりません|ありません)", b):
        return True
    return bool(NF_RE.search(b)) and len(b) < 160 and not VALUE_RE.search(b)


def clean(text):
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    t = t.replace("<think>", "").replace("</think>", "")
    t = re.sub(r"^\s*(analysis|assistant|final)\s*:?", "", t, flags=re.I)
    # 先頭に英語の検討メモが漏れた場合は、最初の日本語/見出し行まで削る
    if re.match(r"\s*(We need|We must|We should|The user|Let's|Let us|I need|I will|According to|Okay|OK,)", t):
        m = re.search(r"(【回答\d+】|^[ \t]*[ぁ-んァ-ヶ一-龥【#*|].*$)", t, flags=re.M)
        t = t[m.start():] if m else ""
    return t.strip()


def split_answers(t, n):
    pieces = re.split(r"(?:^|\n)\s*[#*]*\s*【回答\s*(\d+)\s*】[#*]*\s*", "\n" + t)
    found = {}
    for i in range(1, len(pieces) - 1, 2):
        try:
            found[int(pieces[i])] = pieces[i + 1].strip()
        except ValueError:
            pass
    if not found and n == 1 and t.strip():
        found[1] = t.strip()
    return found


def norm_ref(s):
    return re.sub(r"[\s　()（）\[\]［］_\-‐]", "", s or "").lower()


def fix_signs(ans, sources):
    """資料の「0〜+5 dBm」を LLM が「0〜5 dBm」と書いた場合に、資料どおりの符号に戻す"""
    for s in sources:
        for sv in s.get("signed", []):
            a, b, unit = sv.split("|")
            ans = re.sub(r"(?<![\d.+\-])%s\s*[〜~～\-–]\s*%s\s*%s" % (re.escape(a), re.escape(b), unit),
                         "%s〜+%s %s" % (a, b, unit), ans)
    return ans


def fix_refs(ans, sources, models=None):
    """参照行を検証して整える。資料にない出典は除き、無ければ上位の出典を付与する。
    複数の型番を扱う質問(比較など)は、型番ごとに少なくとも1つの出典を付ける"""
    body_lines, cited = [], []
    for line in ans.splitlines():
        stripped = line.strip()
        m = re.match(r"^[*>\-\s]*(参照|出典|参考)\s*[:：]\s*(.*)$", stripped)
        if m:
            # 資料名に「／」「,」を含む資料(H-DW-CFP2／DCO、OPL-3008DW-A,B など)を区切り文字で分断しないよう、先に資料名を置き換えておく
            refline = m.group(2)
            for si, s in enumerate(sorted(sources, key=lambda s: -len(s["src"]))):
                refline = refline.replace(s["src"], "\x00%d\x00" % si)
            for x in re.split(r"[、,／/]|\s{2,}", refline):
                for si, s in enumerate(sorted(sources, key=lambda s: -len(s["src"]))):
                    x = x.replace("\x00%d\x00" % si, s["src"])
                if x.strip():
                    cited.append(x.strip())
            continue
        for mm in re.finditer(r"【出典:\s*([^|】]+?)\s*(?:\|\s*([^】]+))?】", line):
            cited.append((mm.group(1) + " " + (mm.group(2) or "")).strip())
        line = re.sub(r"【出典:[^】]*】", "", line)
        body_lines.append(line)
    body = "\n".join(body_lines).strip()
    if not body or is_not_found(body):
        return body if body else NOT_FOUND
    valid = []
    # 同じ資料が複数ページあるときは、ページ(シート)が分かるものを優先して照合する
    ordered = sorted(sources, key=lambda s: 0 if s.get("page") else 1)
    for c in cited:
        cn = norm_ref(re.sub(r"p\.?\s*\d+|\d+ページ.*", "", c))
        for s in ordered:
            if cn and (cn in norm_ref(s["src"]) or norm_ref(s["src"]) in cn):
                ref = s["ref"]
                pm = re.search(r"p\.?\s*(\d+)|(\d+)ページ", c)
                if pm and s.get("page", "").startswith("p."):   # 一覧ブロック(ページが「コマンド一覧 4章(70〜75ページ)」など)は出典の表記のまま使う
                    ref = "%s p.%s" % (s["src"], pm.group(1) or pm.group(2))
                if ref not in valid:
                    valid.append(ref)
                break
    # Excel 資料の参照にシート名が無いときは、同じ資料のシート名付きの検索結果から補う
    for i, v in enumerate(valid):
        if re.search(r"\.xlsx?$", v, re.I):
            alt = next((s["ref"] for s in sources if s.get("page") and v == s["src"]), None)
            if alt:
                valid[i] = alt
    valid = list(dict.fromkeys(valid))
    if not valid and sources:
        valid = [sources[0]["ref"]]
    hbody = re.sub(r"[‐‑‒–—―−]", "-", body)  # LLM が型番・資料名に使う全角/特殊ハイフンを揃えて照合する
    # 本文で資料名を挙げているのに参照に無い場合は、その資料の出典も付ける
    for s in ordered:
        stem = re.sub(r"\.(pdf|xlsx?|docx?|txt|md)$", "", s["src"], flags=re.I)
        if len(stem) >= 6 and norm_ref(stem) in norm_ref(hbody) and not any(v.startswith(s["src"]) for v in valid):
            valid.append(s["ref"])
    # 本文に「資料名 の Nページ」とあるのに参照のページが違う場合は、本文のページに合わせる
    for i, v in enumerate(valid):
        m = re.match(r"(.+?) p\.(\d+)$", v)
        if not m:
            continue
        stem = re.sub(r"\.(pdf|xlsx?)$", "", m.group(1), flags=re.I)
        pages = re.findall(r"%s[^\n]{0,20}?(?:の\s*)?(?:(\d+)\s*ページ|p\.\s*(\d+))" % re.escape(stem).replace("\\-", "[-‐‑]"), hbody)
        pg = [a or b for a, b in pages]
        if pg and m.group(2) not in pg:
            valid[i] = "%s p.%s" % (m.group(1), pg[0])
    valid = list(dict.fromkeys(valid))
    if models and len(models) >= 2:
        for m in models:
            covered = any(m in s.get("models", []) for s in sources for v in valid if v.startswith(s["src"]))
            extra = next((s["ref"] for s in sources if m in s.get("models", [])), None)
            if not covered and extra and extra not in valid:
                valid.append(extra)
    if valid:
        body += "\n\n参照: " + " ／ ".join(valid)
    return body


def fallback(sources):
    if not sources:
        return NOT_FOUND
    s = sources[0]
    return ("(回答の自動生成に失敗したため、検索で見つかった該当箇所をそのまま表示します。内容は原本でご確認ください)\n> "
            + s["excerpt"].replace("\n", "\n> ") + "\n\n参照: " + s["ref"])


LOC_COLS = {"name": "出典名", "orig": "元ファイル名", "path": "格納先"}     # 格納先一覧(エクセル)の列名


def nf(s):
    import unicodedata
    return unicodedata.normalize("NFKC", s or "").strip()


def loc_table(*results):
    """格納先一覧の検索結果(エクセルの 1 行 = 1 件。「"列名":"値";"列名":"値"」の形)から、資料名 → (元ファイル名, 格納先) の表を作る"""
    table = {}
    for res in results:
        for item in res or []:
            c = item.get("content", "") if isinstance(item, dict) else str(item)
            row = {k: (re.search(r'"%s"\s*:\s*"(.*?)"\s*(?:;|$)' % re.escape(col), c, re.S) or [None, ""])[1].strip() for k, col in LOC_COLS.items()}
            if row["name"] and row["path"]:
                table[nf(row["name"])] = (row["orig"], row["path"])
    return table


def add_locations(a, srcs, table):
    """「参照:」の行に出ている資料のうち、格納先一覧に格納先がある資料について、参照の下に「格納先:」の行を付ける"""
    if not table or "参照: " not in a:
        return a
    lines = a.split("\n")
    i = max(k for k, l in enumerate(lines) if l.startswith("参照: "))
    names = sorted({s["src"] for s in srcs if s["src"] in lines[i]}, key=lambda n: lines[i].index(n))
    add = []
    for n in names:
        if nf(n) in table:
            orig, path = table[nf(n)]
            add.append("格納先: `%s`" % (path.rstrip("\\") + ("\\" + orig if orig else "")))
    return "\n".join(lines[:i + 1] + add + lines[i + 1:])


def main(text: str, plan_json: str, meta_json: str, prefix: str, loc1: list = None, loc2: list = None) -> dict:
    try:
        plan = json.loads(plan_json or "{}")
        meta = json.loads(meta_json or "[]")
    except Exception:
        plan, meta = {}, []
    parts = plan.get("parts", [])
    locs = loc_table(loc1, loc2)
    rag_count = len([p for p in parts if p.get("type") == "rag"])
    answers = split_answers(clean(text), rag_count)
    # LLM が固定回答の質問も含めて元の質問の番号で【回答n】を振った場合は、元の番号で対応付ける
    if answers and max(answers) > rag_count and max(answers) <= len(parts):
        answers = {sum(1 for q in parts[:i + 1] if q.get("type") == "rag"): answers.get(i + 1, "")
                   for i, q in enumerate(parts) if q.get("type") == "rag"}
    out, ri = [], 0
    for p in parts:
        if p.get("type") == "rag":
            ri += 1
            srcs = meta[ri - 1]["sources"] if ri - 1 < len(meta) else []
            a = answers.get(ri, "").strip()
            a = fix_refs(fix_signs(a, srcs), srcs, p.get("models")) if a else fallback(srcs)
            vers = re.findall(r"(\d+\.\d{2}\.\d{2})", p.get("text", ""))
            if len(vers) >= 2 and "\n参照: " in a:
                have = a.split("\n参照: ")[-1]
                add = [next((s["ref"] for s in srcs if "Ver.%s" % v in s["src"]), "") for v in vers]
                add = [x for x in add if x and x.split(" p.")[0] not in have]
                if add:
                    a += " ／ " + " ／ ".join(add)
            if p.get("version") and VERSION_Q_RE.search(p.get("text", "")):
                # バージョン(差分・追加・削除)の質問: 参照を付けられない回答は「関連記載なし」とする。
                # 「どのバージョンで追加されたか」を問う質問は、資料に明記が無い旨の回答(関連しそうな記載の紹介を含む)も同じ扱いにする
                body_only = a.split("\n\n参照: ")[0]
                unstated = bool(ASK_VERSION_RE.search(p.get("text", ""))) and bool(UNSTATED_RE.search(body_only))
                if "参照: " not in a or unstated:
                    a = NO_RELATED
            a = add_locations(a, srcs, locs)
            if p.get("note"):
                a = p["note"] + "\n" + a
            if p.get("tail"):
                a += "\n\n" + p["tail"]
        else:
            a = p.get("answer", NOT_FOUND)
        out.append((p.get("text", ""), a))
    if len(out) == 1:
        final = out[0][1]
    else:
        final = "\n\n".join("### %d. %s\n%s" % (i + 1, q, a) for i, (q, a) in enumerate(out))
    return {"answer": ((prefix or "") + final).strip()}
