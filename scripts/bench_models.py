import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from aidj.config import load as _load_cfg
_cfg = _load_cfg()
BASE = _cfg.llm.base_url
KEY = _cfg.llm.api_key

import asyncio, json, time
from openai import AsyncOpenAI


SYS = (
    "你是一个中文电台主持人，名叫阿哲，主持一档深夜音乐节目。"
    "你的口播自然、口语化、有温度，像真人对着麦克风说话，不像广告词。"
    "禁止使用：接下来让我们一起来听、敬请欣赏、话不多说、让我们一起、带你走进、"
    "以上就是、感谢收听、音乐的魅力、治愈你的心灵。"
    "不要念成书，不要用书面语，不要用emoji和markdown。"
    "每次只输出一段口播，不要任何解释、不要引号、不要标注。"
)

USER = """当前时间：凌晨1点12分。刚刚播完的是《九万字》，张靓颖。
接下来要播的是《晴天》，周杰伦，2003年的歌。
请写一段串场口播，25到55个字，一句到两句，像深夜电台主持人自然过渡到下一首。"""

MODELS = ["volcengine/deepseek-v4.1-flash", "glm-5.3-flash", "qwen3.8-flash", "MiniMax-M3.1-Flash", "hy4-flash"]

async def one(c, m):
    t0 = time.monotonic()
    try:
        r = await asyncio.wait_for(c.chat.completions.create(
            model=m, messages=[{"role":"system","content":SYS},{"role":"user","content":USER}],
            max_tokens=400, temperature=1.0), timeout=60)
        dt = time.monotonic() - t0
        msg = r.choices[0].message
        txt = (msg.content or "").strip()
        reason = getattr(msg, "reasoning_content", None) or ""
        print(f"\n=== {m}  {dt:.1f}s  content_len={len(txt)} reason_len={len(reason)}")
        print(txt if txt else "(EMPTY CONTENT)")
    except Exception as e:
        print(f"\n=== {m} FAILED {time.monotonic()-t0:.1f}s {type(e).__name__}: {e}")

async def main():
    c = AsyncOpenAI(api_key=KEY, base_url=BASE, timeout=60)
    await asyncio.gather(*[one(c, m) for m in MODELS])

asyncio.run(main())
