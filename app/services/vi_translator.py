from __future__ import annotations

import asyncio
import urllib.parse
from typing import Dict, List

import httpx

_TRANSLATE_CACHE: Dict[str, str] = {}

TRANSLATE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


async def translate_ja_to_vi(client: httpx.AsyncClient, text: str) -> str:
    clean = " ".join((text or "").split()).strip()
    if not clean:
        return ""
    if clean in _TRANSLATE_CACHE:
        return _TRANSLATE_CACHE[clean]

    # Truncate overly long input for fast, reliable single-request translation
    clipped = clean[:480]
    url = (
        "https://translate.googleapis.com/translate_a/single"
        "?client=gtx&sl=ja&tl=vi&dt=t&q=" + urllib.parse.quote(clipped)
    )
    try:
        resp = await client.get(url, headers=TRANSLATE_HEADERS, timeout=8.0)
        if resp.status_code != 200:
            return ""
        data = resp.json()
        translated = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0]).strip()
        if translated:
            _TRANSLATE_CACHE[clean] = translated
            if len(_TRANSLATE_CACHE) > 800:
                # Simple eviction to bound memory
                for old_k in list(_TRANSLATE_CACHE.keys())[:200]:
                    _TRANSLATE_CACHE.pop(old_k, None)
        return translated
    except Exception:
        return ""


async def translate_batch_ja_to_vi(
    client: httpx.AsyncClient, texts: List[str], concurrency: int = 8
) -> List[str]:
    sem = asyncio.Semaphore(concurrency)

    async def _one(t: str) -> str:
        async with sem:
            return await translate_ja_to_vi(client, t)

    results = await asyncio.gather(*[_one(t) for t in texts], return_exceptions=True)
    return [r if isinstance(r, str) else "" for r in results]
