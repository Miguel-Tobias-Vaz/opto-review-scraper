import os
from pathlib import Path
from playwright.sync_api import sync_playwright

from scraper.config.settings import (
    HEADLESS,
    SLOW_MO,
    PAGE_TIMEOUT,
    random_user_agent,
)

_CI_FLAGS = ("1", "true", "yes")
_CHROMIUM_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-infobars",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]


def _is_ci() -> bool:
    return (
        os.environ.get("SCRAPER_CI", "").strip().lower() in _CI_FLAGS
        or os.environ.get("CI", "").strip().lower() in _CI_FLAGS
    )


class BrowserManager:
    def __init__(self, store_name: str):
        self.playwright = sync_playwright().start()
        self._browser = None
        ua = random_user_agent()

        if _is_ci():
            # GitHub Actions: contexto normal + viewport fixo (persistent context falha no headless Linux)
            self._browser = self.playwright.chromium.launch(
                headless=HEADLESS,
                slow_mo=SLOW_MO,
                args=_CHROMIUM_ARGS,
            )
            self.context = self._browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=ua,
            )
        else:
            base_dir = Path(__file__).resolve().parent.parent
            profile_dir = base_dir / f"browser_profile_{store_name}"
            profile_dir.mkdir(parents=True, exist_ok=True)

            self.context = self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=HEADLESS,
                slow_mo=SLOW_MO,
                args=[*_CHROMIUM_ARGS, "--start-maximized"],
                viewport=None,
                user_agent=ua,
            )

        self.context.set_default_timeout(PAGE_TIMEOUT)

    def get_page(self):
        return self.context.new_page()

    def close(self):
        try:
            self.context.close()
        except Exception:
            pass

        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass

        try:
            self.playwright.stop()
        except Exception:
            pass