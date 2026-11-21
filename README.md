# OPTO Review Scraper

Coleta produtos na **Kabum**, **Pichau** e **Terabyte** (Python + Playwright),
grava no Supabase e dispara o webhook do [OPTO Review](https://github.com/clcarmo/opto-review).

Inclui um **dashboard local** (`local-viewer/`) para iniciar/parar o scraper,
ver o plano de coleta e acompanhar o progresso.

---

## Estrutura do repositório

```
opto-review-scraper/
├── scraper/                 # pacote Python (python -m scraper)
│   ├── main.py              # CLI e orquestração
│   ├── browser/             # Playwright: browser, navigator, delays
│   ├── crawlers/            # estratégias paginada e scroll
│   ├── config/              # categorias, settings, specs
│   ├── stores/              # seletores por loja
│   ├── extractors/          # listagem, PDP, specs
│   ├── modes/               # inventário e scanner
│   ├── utils/               # API, Supabase, checkpoint, normalizer
│   ├── data/                # JSONs locais (gitignored)
│   ├── logs/                # logs (gitignored)
│   ├── profiles/            # perfis Chromium por loja (gitignored)
│   └── runner.py            # execução sequencial/paralela por loja
├── local-viewer/            # dashboard React + API local (server.py)
├── supabase/                # schema e migrations
├── scripts/                 # import e wrappers
├── instalar.bat            # instala tudo (Python, Node, deps, build, chaves)
├── iniciar.bat             # abre o dashboard em http://localhost:8088
├── iniciar-scraper.bat     # scraper pela linha de comando
└── requirements.txt
```

---

## Início rápido (Windows)

1. Dois cliques em **`instalar.bat`** — instala Python/Node (via winget, se faltar),
   dependências, Chromium, build do dashboard, e abre os arquivos de chave
   (`supabase\.env`, `scraper\.env`, `local-viewer\public\config.js`) para preencher.
2. Dois cliques em **`iniciar.bat`** — abre o dashboard em http://localhost:8088.

Scraper sem dashboard: `iniciar-scraper.bat` (menu) ou
`iniciar-scraper.bat --store pichau --mode incremental --limit 0`.

Desenvolvimento do dashboard (hot reload): `cd local-viewer`, `python server.py`
numa janela e `npm run dev` em outra → http://localhost:5173.

### Linux / macOS

```bash
pip install -r requirements.txt
playwright install chromium
cp scraper/.env.example scraper/.env
python -m scraper
```

---

## Modos

| Modo | Uso |
|------|-----|
| `incremental` | PDP só se produto novo ou preço mudou (diário) |
| `complete` | Visita todas as PDPs |
| `simple` | Só vitrine (nome, preço, imagem) |
| `inventory` | Conta itens/páginas sem PDP — gera o plano (~1 min/loja) |
| `scanner` | Percorre a listagem e mede cobertura de campos por loja |

```bash
python -m scraper --store pichau --mode inventory
python -m scraper --store terabyte --mode incremental --limit 0
python -m scraper --store kabum --mode complete --limit 10 --fresh
```

| Argumento | Descrição |
|-----------|-----------|
| `--store` | kabum, pichau, terabyte, all |
| `--mode` | incremental, complete, simple, inventory, scanner |
| `--limit` | Máximo por categoria (`0` = ilimitado) |
| `--fresh` | Apaga checkpoint |
| `--category` | Ex.: `mouse,teclado` |
| `--parallel-stores` | Lista de lojas em paralelo |

---

## Conectar ao backend

`scraper/.env`:

```env
API_URL=http://localhost:3000/api/webhooks/atualizar-precos
SCRAPER_API_KEY=mesma_chave_do_backend
```

Sem `.env` os JSONs ainda são salvos em `scraper/data/produtos_<loja>.json`.

---

## Variáveis opcionais (`scraper/.env`)

| Variável | Efeito |
|----------|--------|
| `SCRAPER_PRODUCTS_PER_CATEGORY` | Limite padrão por categoria |
| `SCRAPER_PAGE_TIMEOUT_MS` | Timeout de navegação (ms) |
| `SCRAPER_SETTLE_TIMEOUT_MS` | Espera networkidle (ms) |
| `SCRAPER_PDP_MAX_ATTEMPTS` | Retentativas na PDP (padrão: 3) |
| `SCRAPER_HEADLESS=1` | Navegador invisível |
| `SCRAPER_CI=1` | Delays menores (GitHub Actions) |
| `SCRAPER_PROFILE_SUFFIX` | Sufixo do perfil (workers paralelos) |
| `SCRAPER_PROXY_URL` | Proxy opcional (`http://usuario:senha@host:porta`) |
| `SCRAPER_MAX_FLUSH_ERRORS` | Abortar após N falhas de upsert/webhook (padrão 3) |
| `SCRAPER_CI_LISTING_ONLY_STORES` | Lojas sem PDP no CI (padrão `pichau,terabyte`) |

---

## Supabase (banco de produção)

1. Crie um projeto em [supabase.com](https://supabase.com)
2. **SQL Editor** → rode o arquivo `supabase/schema.sql` (RLS ativo, leitura pública)
3. **Settings → API** → copie **Project URL** e **service_role key**

```powershell
copy supabase\.env.example supabase\.env
python scripts/import_to_supabase.py
```

---

## GitHub Actions

Repo **público** = minutos ilimitados.

Timeout por execução: **6h**. Checkpoint por onda é **retomado** (`--resume` + cache)
se o job estourar o timeout — use `fresh: true` no disparo manual para zerar.

**Pichau / Terabyte:** rode no PC local (anti-bot + perfil Chromium em
`scraper/profiles/`). No Actions elas caem para listagem-only em `complete`
(`SCRAPER_CI_LISTING_ONLY_STORES=pichau,terabyte`). Para tentar PDP no CI,
cadastre o secret `SCRAPER_PROXY_URL` e esvazie essa env. Evite 2 workers nessas
lojas — aumenta bloqueio.

Secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, opcionalmente
`SCRAPER_API_URL`, `SCRAPER_API_KEY` e `SCRAPER_PROXY_URL`.

CI roda Kabum **2× por dia** (categorias diferentes):
- **06:00 BRT** — periféricos (`teclado`, `fone_de_ouvido`, `mouse`, `monitores`)
- **18:00 BRT** — hardware (`processadores`, `placa_mae`, `memorias`, `placa_de_video`, `ssd`, `fonte`)

Cada onda reconcilia estoque **só das categorias da fatia** (itens que sumiram
da vitrine ficam `disponivel=false`).

### Qualidade local

```powershell
pip install -r requirements-dev.txt
python -m ruff check scraper tests
python -m pytest
cd local-viewer
npm run typecheck
npm run build
```

O workflow `quality.yml` executa essas verificações em pushes e pull requests.

---

## Onde mexer

| Problema | Arquivo |
|----------|---------|
| Seletor quebrado | `scraper/stores/<loja>.py` |
| Paginação / bloqueio | `scraper/browser/navigator.py` |
| Specs vazias na PDP | `scraper/extractors/specs_parser.py` |
| Inventário / scanner | `scraper/modes/inventory.py` |
| Dashboard / API local | `local-viewer/` |

### Pipeline (modo complete)

Listagem → valida URL → abre PDP (com retry) → `normalize_product` → webhook + JSON.

---

## Saída

| Caminho | Conteúdo |
|---------|----------|
| `scraper/data/produtos_<loja>.json` | Última coleta |
| `scraper/data/inventory_<loja>.json` | Plano (modo inventory/scanner) |
| `scraper/logs/scraper_<loja>.log` | Log + resumo |
| `scraper/profiles/<loja>/` | Perfil Chromium persistente |

---

## Licença

Projeto acadêmico (TCC) — OPTO Review.
