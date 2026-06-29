# OPTO Review Scraper

Coleta produtos na **Kabum**, **Pichau** e **Terabyte** (Python + Playwright) e envia para a API do [OPTO Review](https://github.com/clcarmo/opto-review) via webhook.

Repositório **standalone** — não inclui frontend nem backend.

---

## Início rápido

### Windows

```powershell
git clone https://github.com/SEU_USUARIO/opto-review-scraper.git
cd opto-review-scraper
.\iniciar-scraper.ps1 -Setup
.\iniciar-scraper.ps1
```

Duplo clique em `iniciar-scraper.bat` também funciona. No menu, **Enter** três vezes = teste rápido (Kabum, completo, 5/cat).

### Linux / macOS

```bash
pip install -r requirements.txt
playwright install chromium
cp scraper/.env.example scraper/.env
python -m scraper
```

---

## Conectar ao backend

`scraper/.env`:

```env
API_URL=http://localhost:3000/api/webhooks/atualizar-precos
SCRAPER_API_KEY=mesma_chave_do_backend
```

Sem `.env` os JSONs ainda são salvos em `scraper/data/produtos_<loja>.json`.

---

## CLI

```bash
python -m scraper --store kabum --mode complete --limit 10 --fresh
python -m scraper --store terabyte --mode complete --category mouse,teclado
```

| Argumento | Descrição |
|-----------|-----------|
| `--store` | kabum, pichau, terabyte, all |
| `--mode` | **complete** (PDP, recomendado) ou simple (só vitrine) |
| `--limit` | Máximo por categoria (`0` = ilimitado) |
| `--fresh` | Apaga checkpoint |
| `--category` | Ex.: `mouse,teclado` |

Ao terminar, o terminal mostra um **resumo** (coletados, specs vazias/incompletas, por categoria).

---

## Variáveis opcionais (`scraper/.env`)

| Variável | Efeito |
|----------|--------|
| `SCRAPER_PRODUCTS_PER_CATEGORY` | Limite padrão por categoria |
| `SCRAPER_PAGE_TIMEOUT_MS` | Timeout de navegação (ms) |
| `SCRAPER_PDP_MAX_ATTEMPTS` | Retentativas na PDP (padrão: 3) |
| `SCRAPER_HEADLESS=1` | Navegador invisível |
| `SCRAPER_CI=1` | Delays menores (GitHub Actions) |

---

## Supabase (banco de produção)

1. Crie um projeto em [supabase.com](https://supabase.com)
2. **SQL Editor** → rode o arquivo `supabase/schema.sql` (RLS ativo, leitura pública)
3. **Settings → API** → copie **Project URL** e **service_role key**

Importação local (após rodar o scraper):

```powershell
copy supabase\.env.example supabase\.env
python scripts/import_to_supabase.py
```

---

## GitHub Actions (grátis)

Repo **público** = minutos ilimitados.

1. Suba este repositório no GitHub
2. **Settings → Secrets and variables → Actions:**

| Secret | Obrigatório | Descrição |
|--------|-------------|-----------|
| `SUPABASE_URL` | Sim | URL do projeto Supabase |
| `SUPABASE_SERVICE_ROLE_KEY` | Sim | Chave service_role (escrita no banco) |
| `SCRAPER_API_URL` | Não | Webhook do backend OPTO Review |
| `SCRAPER_API_KEY` | Não | Chave do webhook (header `x-api-key`) |

3. **Actions → Scraper agendado** — manual ou toda segunda 06:00 UTC

Fluxo no CI: scrape → import Supabase → artefatos JSON/log.

---

## Estrutura do código

```
scraper/
├── main.py              # CLI e orquestração
├── config/              # categorias, settings, recommendation_specs
├── stores/              # seletores CSS (kabum, pichau, terabyte)
├── extractors/          # listagem, PDP, parser de specs
├── utils/               # normalizer, inferência, API
└── data/  logs/         # saída local (gitignored)
```

### Pipeline (modo complete)

Listagem → valida URL → abre PDP (com retry) → `normalize_product` → webhook + JSON.

Specs de saída (`especificacoes_padronizadas`) são **enxutas** (~5–7 campos por categoria). Ver `scraper/config/recommendation_specs.py`.

### Onde mexer

| Problema | Arquivo |
|----------|---------|
| Seletor quebrado | `stores/<loja>.py` |
| Specs vazias na PDP | `extractors/specs_parser.py` |
| Alias de spec | `utils/normalizer.py` |
| Inferência pelo título | `utils/spec_inference.py` |
| URL inválida | `extractors/product_record.py` |

---

## Saída

| Caminho | Conteúdo |
|---------|----------|
| `scraper/data/produtos_<loja>.json` | Última execução da loja |
| `scraper/logs/scraper_<loja>.log` | Log + resumo |
| Webhook | `POST` com `x-api-key` |

---

## Licença

Projeto acadêmico (TCC) — OPTO Review.
