import os
from pathlib import Path
from playwright.sync_api import sync_playwright

from scraper.config.settings import (
    HEADLESS,
    SLOW_MO,
    PAGE_TIMEOUT,
    random_user_agent,
)


class BrowserManager:
    def __init__(self, store_name: str):
        self.playwright = sync_playwright().start()

        base_dir = Path(__file__).resolve().parent.parent
        profile_dir = base_dir / f"browser_profile_{store_name}"
        profile_dir.mkdir(parents=True, exist_ok=True)

        self.context = self.playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=HEADLESS,
            slow_mo=SLOW_MO,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
                "--disable-infobars",
            ],
            viewport=None,
            user_agent=random_user_agent(),
        )

        self.context.set_default_timeout(PAGE_TIMEOUT)

    def get_page(self):
        return self.context.new_page()

    def close(self):
        try:
            self.context.close()
        except Exception:
            pass

        try:
            self.playwright.stop()
        except Exception:
            pass