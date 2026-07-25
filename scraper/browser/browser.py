import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from scraper.config.settings import (
    HEADLESS,
    PAGE_TIMEOUT,
    SLOW_MO,
    random_user_agent,
)

_CI_FLAGS = ("1", "true", "yes")
_CHROMIUM_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-infobars",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-features=IsolateOrigins,site-per-process",
]

_STEALTH_INIT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = window.chrome || { runtime: {} };
Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'pt', 'en-US', 'en'] });
"""

_CONTEXT_KWARGS = {
    "locale": "pt-BR",
    "timezone_id": "America/Sao_Paulo",
    "extra_http_headers": {
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    },
}


def _is_ci() -> bool:
    return (
        os.environ.get("SCRAPER_CI", "").strip().lower() in _CI_FLAGS
        or os.environ.get("CI", "").strip().lower() in _CI_FLAGS
    )


def _apply_stealth(context) -> None:
    try:
        context.add_init_script(_STEALTH_INIT)
    except Exception:
        pass


class BrowserManager:
    def __init__(self, store_name: str, slow_mo: int | None = None):
        self.playwright = sync_playwright().start()
        self._browser = None
        ua = random_user_agent()
        slow_mo = SLOW_MO if slow_mo is None else slow_mo

        if _is_ci():
            # GitHub Actions: contexto normal + viewport fixo (persistent context falha no headless Linux)
            launch_args = [*_CHROMIUM_ARGS, "--headless=new"]
            self._browser = self.playwright.chromium.launch(
                headless=HEADLESS,
                slow_mo=slow_mo,
                args=launch_args,
                ignore_default_args=["--enable-automation"],
            )
            proxy_url = os.environ.get("SCRAPER_PROXY_URL", "").strip()
            ctx_kwargs = {
                "viewport": {"width": 1920, "height": 1080},
                "user_agent": ua,
                **_CONTEXT_KWARGS,
            }
            if proxy_url:
                ctx_kwargs["proxy"] = {"server": proxy_url}
            self.context = self._browser.new_context(**ctx_kwargs)
            _apply_stealth(self.context)
        else:
            # Perfis em scraper/profiles/<loja>[_sufixo]/
            # Workers paralelos na mesma loja precisam de perfis distintos —
            # o Chromium trava o user_data_dir.
            profiles_root = Path(__file__).resolve().parent.parent / "profiles"
            suffix = os.environ.get("SCRAPER_PROFILE_SUFFIX", "").strip()
            profile_name = f"{store_name}_{suffix}" if suffix else store_name
            profile_dir = profiles_root / profile_name
            profile_dir.mkdir(parents=True, exist_ok=True)

            persistent_kwargs = dict(_CONTEXT_KWARGS)
            proxy_url = os.environ.get("SCRAPER_PROXY_URL", "").strip()
            if proxy_url:
                persistent_kwargs["proxy"] = {"server": proxy_url}

            self.context = self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=HEADLESS,
                slow_mo=slow_mo,
                args=[*_CHROMIUM_ARGS, "--start-maximized"],
                viewport=None,
                user_agent=ua,
                **persistent_kwargs,
            )
            _apply_stealth(self.context)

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