import re, sys, urllib.request, html

def get(url, n=3000):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    try:
        raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
    except Exception as e:
        return f"FAIL {type(e).__name__}: {e}"
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", s))
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    kw = ["元/万字符", "元/千字符", "万字符", "字符", "价格", "定价", "/1M", "per 1M", "credit", "$", "¥", "TTS", "语音合成"]
    keep = []
    for i, l in enumerate(lines):
        if any(k in l for k in kw) and len(l) < 180:
            keep.append(l)
    return "\n".join(dict.fromkeys(keep))[:n]

for u in sys.argv[1:]:
    print("=" * 25, u)
    print(get(u))
