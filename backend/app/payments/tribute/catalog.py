"""Read-only merchant catalog verification; never trust a client-supplied price or ID."""
from dataclasses import dataclass
import os
import re
import time
from urllib.parse import urlparse, parse_qs
import aiohttp


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    link_code: str
    rub_kopecks: int
    days: int
    periods: int
    seconds: int


PLANS = {
    "intro": Plan("intro", "Знакомство", "OJY", 39900, 7, 1, 1500),
    "plus": Plan("plus", "Совёнок Plus", "OK0", 499000, 30, 1, 216000),
    "premium": Plan("premium", "Совёнок Premium", "OK1", 1299000, 30, 3, 216000),
}


def link_code(plan):
    code = os.getenv("TRIBUTE_PRODUCT_" + plan.code.upper()) or plan.link_code
    return code if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code) else ""


def verified_products(rows):
    """Match the merchant's authenticated webLink, price and digital product type."""
    products = {}
    seen = set()
    for raw in rows:
        try:
            if raw.get("type") != "digital" or raw.get("status") != "approved" or raw.get("isCustom"):
                continue
            product_id = raw["id"]
            if type(product_id) is not int or product_id <= 0 or product_id in seen:
                continue
            web = urlparse(raw["webLink"])
            link = urlparse(raw["link"])
            for p in PLANS.values():
                code = link_code(p)
                if not code or web.scheme != "https" or web.netloc != "web.tribute.tg" or web.path.rstrip("/") != "/p/"+code:
                    continue
                if raw.get("currency","").upper() != "RUB" or raw.get("amount") != p.rub_kopecks:
                    continue
                if (link.scheme != "https" or link.netloc not in {"t.me", "telegram.me"} or
                    link.path not in {"/tribute/app", "/tribute_bot/app"} or parse_qs(link.query).get("startapp") != ["p"+code]):
                    continue
                # Digital access inside Telegram must use Stars. If Tribute has not
                # enabled Stars for the product, do not expose its checkout.
                if raw.get("starsAmountEnabled") is not True:
                    continue
                if p.code == "premium" and re.search(r"200\s*час", raw.get("description") or "", re.I):
                    continue
                stars = raw.get("starsAmount")
                products[p.code] = {"id":product_id, "url":"https://t.me/tribute/app?startapp=p"+code,
                    "stars":stars if type(stars) is int and stars>0 else None}
                seen.add(product_id)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return products


_cache = None
async def catalog():
    global _cache
    key = os.getenv("TRIBUTE_API_KEY", "")
    if not key:
        return {}
    codes = tuple(link_code(p) for p in PLANS.values())
    if not all(codes) or len(set(codes)) != len(codes):
        return {}
    # Cache only successful reads. No key is ever returned to the browser or written to logs.
    cache_key = (key, codes)
    now = time.monotonic()
    if _cache and _cache[0] == cache_key and now < _cache[1]:
        return _cache[2]
    rows = []
    timeout = aiohttp.ClientTimeout(total=7)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        for page in range(1, 21):
            async with client.get("https://tribute.tg/api/v1/products", headers={"Api-Key":key},
                    params={"type":"digital","page":page,"size":100}, allow_redirects=False) as response:
                response.raise_for_status()
                data = await response.json()
                batch = data.get("rows")
                if not isinstance(batch, list):
                    raise ValueError("Invalid catalog response")
                rows.extend(batch)
                result = verified_products(rows)
                if len(result) == len(PLANS) or len(batch) < 100:
                    _cache = (cache_key, now+60, result)
                    return result
    raise ValueError("Catalog exceeds page limit")


async def checkout_urls(owner=False):
    live = os.getenv("TRIBUTE_DIGITAL_CHECKOUT_ENABLED") == "true"
    test = owner and os.getenv("TRIBUTE_TEST_CHECKOUT") == "true"
    if not (live or test):
        return {}
    try:
        products = await catalog()
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
        return {}
    return {code: product["url"] for code,product in products.items()
            if (live or code=="intro") and (code!="premium" or os.getenv("TRIBUTE_PREMIUM_ENABLED")=="true")}

async def merchant_status():
    """Only the project owner sees these non-secret diagnostics."""
    configured = bool(os.getenv("TRIBUTE_API_KEY"))
    try:
        products = await catalog() if configured else {}
        error = None
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
        products = {}
        error = "Не удалось получить каталог Tribute"
    return {"configured":configured,"live":os.getenv("TRIBUTE_DIGITAL_CHECKOUT_ENABLED")=="true",
        "test":os.getenv("TRIBUTE_TEST_CHECKOUT")=="true",
        "premium_enabled":os.getenv("TRIBUTE_PREMIUM_ENABLED")=="true",
        "error":error,"products":[{"plan":p.name,"code":p.code,"verified":p.code in products,
             "id":products.get(p.code,{}).get("id"),"stars":products.get(p.code,{}).get("stars")} for p in PLANS.values()]}
