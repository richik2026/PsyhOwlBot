"""Do not start Telegram polling until the API and database really are ready."""
import json
import os
import sys
import time
import urllib.request


def main():
    print("[BOT_BOOT_V3] Waiting for API and database readiness", flush=True)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while True:
        try:
            with opener.open("http://api:8000/health", timeout=10) as response:
                if response.status == 200 and json.load(response).get("status") == "ok":
                    print("[BOT_BOOT_V3] API and database are ready; starting Telegram bot", flush=True)
                    os.execv(sys.executable, [sys.executable, "bot_runner.py"])
        except (OSError, ValueError):
            pass
        time.sleep(5)


if __name__ == "__main__":
    main()
