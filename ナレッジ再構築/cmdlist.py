import re, glob, collections, sys
O = sys.argv[1] if len(sys.argv) > 1 else "k5/ナレッジ登録用_v5/"
def load(pattern):
    t = "".join(open(f, encoding="utf-8").read() + "\n\n" for f in sorted(glob.glob(O + pattern)))
    docs = collections.OrderedDict()
    for b in re.split(r"\n\n(?=【出典:)", t):
        m = re.match(r"【出典: (.+?) \| (\d+)ページ.*?】\n", b)
        if m: docs.setdefault(m.group(1), collections.OrderedDict()).setdefault(int(m.group(2)), []).append(b[m.end():])
    return docs
H = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,4})\.?[ 　]+(\S.{0,60}?)\s*$")
CMD = re.compile(r"^(?:no )?(?:configure|show|write|reboot|system-download|clear|ping|telnet|logout|exit|version|flush-config|copy|erase|reset|set|debug|upload|download|restore|backup|quit|help|traceroute|enable|disable|login|password|history|terminal)\b[ \w<>\[\]|{}\-./:,()\"']*$")
def apresia(pages):
    """ページごとに、最後の見出しと「コマンド」〜「構文」の間のコマンドを取り出す"""
    out = []
    for p, parts in pages.items():
        lines = [l.strip() for l in "\n".join(parts).split("\n")]
        heads = [(m.group(1), m.group(2)) for l in lines[:8] for m in [H.match(l)] if m and not re.match(r"^\d+/\d+$", l)]
        if "コマンド" not in "".join(lines) or not heads: continue
        try: i = next(k for k, l in enumerate(lines) if l.startswith("コマンド"))
        except StopIteration: continue
        j = next((k for k in range(i, len(lines)) if lines[k].startswith("構文")), min(i + 15, len(lines)))
        seg = [re.sub(r"^コマンド\s*", "", l) for l in lines[i:j]]
        cmds = []
        for l in seg:
            l = re.sub(r"\s+", " ", l).strip()
            if l and CMD.match(l) and l not in cmds: cmds.append(l)
        if cmds: out.append((p, heads[-1][0], heads[-1][1], heads[0], cmds))
    return out
if __name__ == "__main__":
    docs = load("01_APRESIA_MC_v5/01-1_*.txt")
    for name, pages in docs.items():
        r = apresia(pages)
        print("##", name, "ページ", len(pages), "コマンド節", len(r), "コマンド行", sum(len(x[4]) for x in r))
        for x in r[10:14]: print("    p.%d %s %s → %s" % (x[0], x[1], x[2], " / ".join(x[4])[:110]))
    d2 = load("02_NEC_GM3200_v5/02-2_*.txt")["GM3200_取扱説明書_MAN_J版_付録.pdf"]
    for p in (20, 21, 30): print("--- 付録 p.%d\n" % p, "\n".join(d2.get(p, ["(なし)"]))[:420])
