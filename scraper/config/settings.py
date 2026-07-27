import os
import random
from pathlib import Path

# ==============================
# BASE DIR
# ==============================

BASE_DIR = Path(__file__).resolve().parents[1]  # pasta scraper

# ==============================
# DEBUG DE EXTRAÇÃO (origem listagem vs detalhe vs normalizer)
# SCRAPER_DEBUG_EXTRACTION=1 no .env grava `_extracao` em cada item (JSON local; removido no POST da API)
# ==============================

EXTRACTION_DEBUG = os.environ.get("SCRAPER_DEBUG_EXTRACTION", "").strip().lower() in (
    "1",
    "true",
    "yes",
)

# ==============================
# MODO TESTE
# ==============================

TEST_MODE = False
TEST_PRODUCT_LIMIT = 2

# Limite de páginas no teste (Kabum / Pichau)
TEST_MAX_PAGES = 1

# ==============================
# Limite por categoria (por loja)
# ==============================
# Padrão: 2 itens por categoria em cada loja (Kabum, Pichau, Terabyte).
# Env SCRAPER_PRODUCTS_PER_CATEGORY: vazio, 0, none, unlimited = ilimitado; caso contrário inteiro.
_ppc = os.environ.get("SCRAPER_PRODUCTS_PER_CATEGORY", "2").strip().lower()
if _ppc in ("", "0", "none", "unlimited", "ilimitado"):
    DEFAULT_PRODUCTS_PER_CATEGORY = None
else:
    try:
        DEFAULT_PRODUCTS_PER_CATEGORY = int(_ppc)
    except ValueError:
        DEFAULT_PRODUCTS_PER_CATEGORY = 2

# ==============================
# CHECKPOINT
# ==============================

ENABLE_CHECKPOINT = True

# ==============================
# Navegador
# ==============================

_scraper_headless = os.environ.get("SCRAPER_HEADLESS", "").strip().lower()
if _scraper_headless in ("1", "true", "yes"):
    HEADLESS = True
elif _scraper_headless in ("0", "false", "no"):
    HEADLESS = False
else:
    # GitHub Actions e outros CI definem CI=true
    HEADLESS = os.environ.get("CI", "").strip().lower() in ("1", "true", "yes")

SLOW_MO = 0 if os.environ.get("SCRAPER_CI", "").strip().lower() in ("1", "true", "yes") else 180
# Pichau costuma precisar de mais tempo; ex.: SCRAPER_PAGE_TIMEOUT_MS=150000
PAGE_TIMEOUT = int(os.environ.get("SCRAPER_PAGE_TIMEOUT_MS", "90000"))

# Espera pela rede "quieta" após carregar. Lojas com analytics contínuo nunca
# ficam idle; passado esse tempo seguimos com o DOM que já existe.
SETTLE_TIMEOUT = int(os.environ.get("SCRAPER_SETTLE_TIMEOUT_MS", "15000"))

# Modo complete: tentativas por PDP (1a + retentativas). Env: SCRAPER_PDP_MAX_ATTEMPTS
try:
    PDP_MAX_ATTEMPTS = max(1, int(os.environ.get("SCRAPER_PDP_MAX_ATTEMPTS", "3")))
except ValueError:
    PDP_MAX_ATTEMPTS = 3

# ==============================
# Delay humano (por loja)
# ==============================
# Kabum tolera ritmo mais curto; Pichau/Terabyte são mais sensíveis a bloqueio.

_STORE_DELAYS_LOCAL = {
    "kabum": (1.2, 3.0),
    "pichau": (3.5, 8.0),
    "terabyte": (3.0, 7.0),
}
_STORE_DELAYS_CI = {
    "kabum": (0.8, 1.8),
    "pichau": (1.5, 3.5),
    "terabyte": (1.5, 3.5),
}

_ci = os.environ.get("SCRAPER_CI", "").strip().lower() in ("1", "true", "yes")
MIN_DELAY = 1.2 if _ci else 3.5  # fallback genérico
MAX_DELAY = 2.5 if _ci else 9.0


def delay_range_for_store(store_name: str | None) -> tuple[float, float]:
    """Retorna (min, max) delay em segundos para a loja."""
    key = (store_name or "").strip().lower()
    table = _STORE_DELAYS_CI if _ci else _STORE_DELAYS_LOCAL
    if key in table:
        return table[key]
    return (MIN_DELAY, MAX_DELAY)


# slow_mo do Playwright por loja (ms entre ações). CI = 0.
_STORE_SLOW_MO_LOCAL = {
    "kabum": 40,
    "pichau": 180,
    "terabyte": 150,
}


def slow_mo_for_store(store_name: str | None) -> int:
    if _ci:
        return 0
    key = (store_name or "").strip().lower()
    return int(_STORE_SLOW_MO_LOCAL.get(key, SLOW_MO))


# Lojas que não devem usar 2 workers (anti-bot)
SINGLE_WORKER_STORES = frozenset({"pichau", "terabyte"})

# Upsert em lote: menos round-trips ao Supabase
try:
    FLUSH_BATCH_SIZE = max(5, int(os.environ.get("SCRAPER_FLUSH_BATCH_SIZE", "40")))
except ValueError:
    FLUSH_BATCH_SIZE = 40

BLOCK_COOLDOWN_MIN = 35
BLOCK_COOLDOWN_MAX = 90
if _ci:
    BLOCK_COOLDOWN_MIN = 2
    BLOCK_COOLDOWN_MAX = 6

# Espera máxima por desafio Cloudflare (navigator). Env: SCRAPER_CF_WAIT_SECONDS
try:
    CF_WAIT_SECONDS = max(5, int(os.environ.get("SCRAPER_CF_WAIT_SECONDS", "20")))
except ValueError:
    CF_WAIT_SECONDS = 20

# ==============================
# Scroll
# ==============================

SCROLL_STEP = 800

# Terabyte (infinite scroll)
_ppc_scroll = os.environ.get("SCRAPER_MAX_SCROLL_PASSES", "").strip()
if _ppc_scroll:
    try:
        MAX_SCROLL_PASSES = max(1, int(_ppc_scroll))
    except ValueError:
        MAX_SCROLL_PASSES = 10
elif os.environ.get("SCRAPER_CI", "").strip().lower() in ("1", "true", "yes"):
    MAX_SCROLL_PASSES = 3
else:
    MAX_SCROLL_PASSES = 10
SCROLL_STALL_LIMIT = 3

# ==============================
# Paginação por loja
# ==============================

MAX_PAGES_BY_STORE = {
    "kabum": 40,
    "pichau": 40,
    "terabyte": 1,  # não usado na prática; Terabyte usa scroll
}

TEST_MAX_PAGES_BY_STORE = {
    "kabum": TEST_MAX_PAGES,
    "pichau": TEST_MAX_PAGES,
    "terabyte": 1,
}

MAX_PRODUCTS_PER_PAGE = 60

# ==============================
# Arquivos base
# ==============================

DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"

MERGED_OUTPUT_FILE = DATA_DIR / "produtos.json"

# ==============================
# User Agents
# ==============================

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/121.0.0.0 Safari/537.36",
]

def random_user_agent():
    return random.choice(USER_AGENTS)

def ensure_base_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(CHECKPOINT_DIR, exist_ok=True)

def worker_suffix() -> str:
    """Sufixo dos arquivos de estado quando há mais de um worker na mesma loja."""
    raw = os.environ.get("SCRAPER_PROFILE_SUFFIX", "").strip()
    return f"_{raw}" if raw else ""

def get_store_output_file(store_name: str) -> str:
    return str(DATA_DIR / f"produtos_{store_name}{worker_suffix()}.json")

def get_store_log_file(store_name: str) -> str:
    return str(LOG_DIR / f"scraper_{store_name}{worker_suffix()}.log")

def get_store_checkpoint_file(store_name: str) -> str:
    return str(CHECKPOINT_DIR / f"checkpoint_{store_name}{worker_suffix()}.json")