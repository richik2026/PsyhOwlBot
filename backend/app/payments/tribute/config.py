import os

TRIBUTE_URL = "https://t.me/tribute/app?startapp=s12Ac"


def checkout_enabled():
    """Only enable checkout after the merchant has configured and tested webhooks."""
    return os.getenv("TRIBUTE_CHECKOUT_ENABLED")=="true" and bool(os.getenv("TRIBUTE_API_KEY"))
