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


# Old codes remain valid for delayed webhooks and refunds only.
PACKS = {
    "hour1": ("Знакомство", 1, 990),
    "hour4": ("Поддержка", 4, 3290),
    "hour12": ("Гармония", 12, 8990),
    "hour24": ("Равновесие", 24, 15990),
    "hour36": ("Без границ", 36, 21990),
}
# Public, case-sensitive Tribute codes. The merchant API must still confirm
# both links, the approved digital product, exact RUB price and Stars.
PACK_LINKS = {
    "hour1": "OUr",
    "hour4": "OUs",
    "hour12": "OUu",
    "hour24": "OUv",
    "hour36": "OUw",
}
LIMITED_VOICE_PACKS = frozenset({"hour1", "hour4"})
for code, (name, hours, rubles) in PACKS.items():
    PLANS[code] = Plan(code, name, PACK_LINKS[code], rubles * 100, 30 if code in LIMITED_VOICE_PACKS else 0, 1, hours * 3600)


def link_code(plan):
    code = os.getenv("TRIBUTE_PRODUCT_" + plan.code.upper()) or plan.link_code
    return code if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code) else ""


def _url_details(raw):
    try:
        web = urlparse(raw.get("webLink") or "")
        link = urlparse(raw.get("link") or "")
        web_match = re.fullmatch(r"/p/([A-Za-z0-9_-]{1,32})/*",web.path) if web.scheme=="https" and web.netloc=="web.tribute.tg" else None
        web_code = web_match.group(1) if web_match else ""
        args = parse_qs(link.query).get("startapp",[])
        tg_code = args[0][1:] if (link.scheme=="https" and link.netloc in {"t.me","telegram.me"} and
            link.path in {"/tribute/app","/tribute_bot/app"} and len(args)==1 and re.fullmatch(r"p[A-Za-z0-9_-]{1,32}",args[0])) else ""
        return web_code,tg_code
    except (ValueError,TypeError,AttributeError):
        return "",""


def _safe_code(value):
    return value if isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}",value) else "—"


def _safe_label(value):
    # Diagnostics are limited to short non-secret catalog metadata.
    return value if isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}",value) else "не указано"


def audit_products(rows):
    """Report each rejected condition without weakening the payment allowlist."""
    products, reports = {}, {}
    seen = set()
    rows = [r for r in rows if isinstance(r,dict)]
    codes = [link_code(p) for p in PLANS.values()]
    for p in PLANS.values():
        code = link_code(p)
        report = {"expected_code":_safe_code(code),"reason":None,"checks":[]}
        reports[p.code] = report
        if not code or codes.count(code)!=1:
            report["reason"]="Укажи уникальный код TRIBUTE_PRODUCT_"+p.code.upper()+" в Timeweb"
            continue
        candidates = [r for r in rows if code in _url_details(r)]
        # Never match by title or price alone. Show only safe link codes as hints.
        if not candidates:
            same_price = [r for r in rows if r.get("amount")==p.rub_kopecks and str(r.get("currency","")).upper()=="RUB"]
            hints = list(dict.fromkeys(_safe_code(_url_details(r)[0] or _url_details(r)[1]) for r in same_price))
            hints = [h for h in hints if h!="—"]
            report["reason"]="Код "+code+" не найден в каталоге автора"
            if hints:
                report["checks"].append("Товары с такой ценой: "+", ".join(hints[:5]))
            continue
        if len(candidates)!=1:
            report["reason"]="В API несколько товаров с этим кодом"
            continue
        raw = candidates[0]
        web_code,tg_code = _url_details(raw)
        product_id = raw.get("id")
        amount = raw.get("amount")
        currency = str(raw.get("currency","")).upper()
        stars = raw.get("starsAmount")
        errors=[]
        if raw.get("type")!="digital" or raw.get("isCustom"):
            errors.append("Тип товара не digital: "+_safe_label(raw.get("type")))
        if raw.get("status")!="approved":
            errors.append("Статус товара: "+_safe_label(raw.get("status"))+" (требуется approved)")
        if type(product_id) is not int or product_id<=0 or product_id in seen or sum(r.get("id")==product_id for r in rows)!=1:
            errors.append("Некорректный или повторный ID товара")
        if web_code!=code:
            errors.append("Код веб-ссылки: "+_safe_code(web_code)+" (ожидается "+code+")")
        if tg_code!=code:
            errors.append("Код Telegram-ссылки: "+_safe_code(tg_code)+" (ожидается "+code+")")
        if currency!="RUB" or type(amount) is not int or amount!=p.rub_kopecks:
            got = str(amount/100) if type(amount) is int and abs(amount)<10**12 else "не указана"
            errors.append("Цена API: "+got+" "+_safe_label(currency)+"; ожидается "+str(p.rub_kopecks//100)+" ₽")
        if raw.get("starsAmountEnabled") is not True:
            flag=raw.get("starsAmountEnabled")
            flag_text="false" if flag is False else "не указан"
            errors.append("Оплата Stars не подтверждена API ("+flag_text+"). В Tribute открой товар, укажи цену в звёздах и сохрани.")
        if p.code=="premium" and re.search(r"200\s*час",str(raw.get("description") or ""),re.I):
            errors.append("В описании всё ещё 200 часов; нужно 180")
        report["id"]=product_id if type(product_id) is int and 0<product_id<2**63 else None
        report["stars"]=stars if type(stars) is int and 0<stars<10**9 else None
        if raw.get("starsAmountEnabled") is True and report["stars"] is None:
            errors.append("Нет цены в Stars. Укажи положительную цену в звёздах в Tribute.")
        if errors:
            report["reason"]=errors[0]
            report["checks"]=errors[1:]
        else:
            products[p.code]={"id":product_id,"url":"https://t.me/tribute/app?startapp=p"+code,"stars":report["stars"]}
            seen.add(product_id)
    return products,reports,len(rows)


def verified_products(rows):
    return audit_products(rows)[0]


_cache = None
async def catalog(*, refresh=False):
    global _cache
    key = os.getenv("TRIBUTE_API_KEY", "")
    if not key:
        _cache = None
        return {}
    codes = tuple(link_code(p) for p in PLANS.values())
    if not any(codes):
        _cache = None
        return {}
    # Cache only successful reads. No key is ever returned to the browser or written to logs.
    cache_key = (key, codes)
    now = time.monotonic()
    if not refresh and _cache and _cache[0] == cache_key and now < _cache[1]:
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
                result,reports,count = audit_products(rows)
                if len(batch) < 100:
                    _cache = (cache_key, now+60, result,reports,count)
                    return result
    raise ValueError("Catalog exceeds page limit")


def digital_live():
    return os.getenv("TRIBUTE_DIGITAL_CHECKOUT_ENABLED", "").strip().lower() == "true"


def test_mode():
    return os.getenv("TRIBUTE_TEST_CHECKOUT", "").strip().lower() == "true"


async def checkout_urls(owner=False):
    live = digital_live()
    test = owner and test_mode()
    if not (live or test):
        return {}
    try:
        products = await catalog()
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
        return {}
    # Switch only once a verified replacement is available.
    if not any(code in products for code in PACKS):
        return {code: product["url"] for code,product in products.items()
                if code not in PACKS and (live or code=="intro")
                and (code!="premium" or os.getenv("TRIBUTE_PREMIUM_ENABLED")=="true")}
    return {code: product["url"] for code,product in products.items()
            if code in PACKS and (live or code=="hour1")}

async def merchant_status():
    """Only the project owner sees these non-secret diagnostics."""
    configured = bool(os.getenv("TRIBUTE_API_KEY"))
    reports,count={},None
    try:
        products = await catalog(refresh=True) if configured else {}
        error = None
        if configured and _cache and len(_cache)==5:
            _,_,_,reports,count=_cache
        elif configured:
            _,reports,_=audit_products([])
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
        products = {}
        error = "Не удалось получить каталог Tribute"
    return {"configured":configured,"live":digital_live(),
        "test":test_mode(),
        "premium_enabled":os.getenv("TRIBUTE_PREMIUM_ENABLED")=="true",
        "error":error,"catalog_count":count,"products":[{"plan":p.name,"code":p.code,"verified":p.code in products,
             "id":products.get(p.code,{}).get("id"),"stars":products.get(p.code,{}).get("stars"),
             **reports.get(p.code,{})} for p in PLANS.values() if p.code in PACKS]}
