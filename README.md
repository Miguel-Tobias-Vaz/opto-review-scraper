# OPTO Review Scraper

Coleta automatizada de produtos na **Kabum**, **Pichau** e **Terabyte** (Playwright + Python). Envia dados normalizados para a API do [OPTO Review](https://github.com/clcarmo/opto-review) via webhook.

Repositório **independente** — não precisa clonar o monorepo do site.

---

## Início rápido

### Windows

```powershell
git clone https://github.com/SEU_USUARIO/opto-review-scraper.git
cd opto-review-scraper
.\iniciar-scraper.ps1 -Setup
.\iniciar-scraper.ps1
```

Duplo clique em `iniciar-scraper.bat` também abre o menu.

### Qualquer sistema

```bash
git clone https://github.com/SEU_USUARIO/opto-review-scraper.git
cd opto-review-scraper
pip install -r requirements.txt
playwright install chromium
cp scraper/.env.example scraper/.env   # edite API_URL e SCRAPER_API_KEY
python -m scraper
```

**Teste rápido no menu:** Enter três vezes → Kabum, modo completo, 5 produtos/categoria.

---

## Conectar ao backend (OPTO Review)

No arquivo `scraper/.env`:

```env
API_URL=https://seu-backend.vercel.app/api/webhooks/atualizar-precos
SCRAPER_API_KEY=mesma_chave_do_backend
```

A chave `SCRAPER_API_KEY` deve ser **idêntica** à do `.env` do backend do projeto principal.

Sem `.env` o scraper ainda grava JSON em `scraper/data/produtos_<loja>.json`.

---

## CLI

```bash
python -m scraper --store kabum --mode complete --limit 10 --fresh
python -m scraper --store terabyte --mode complete --category mouse,teclado
python -m scraper --store all --mode complete --limit 5 --fresh
```

| Argumento | Descrição |
|-----------|-----------|
| `--store` | kabum, pichau, terabyte, all |
| `--mode` | simple (vitrine) ou **complete** (PDP — recomendado) |
| `--limit` | Máximo por categoria (`0` = ilimitado) |
| `--fresh` | Apaga checkpoint e recomeça |
| `--category` | Ex.: `mouse,teclado` |

---

## Rodar de graça (GitHub Actions)

Repo **público** = minutos grátis ilimitados.

1. Suba este repositório no GitHub
2. **Settings → Secrets:** `SCRAPER_API_URL`, `SCRAPER_API_KEY`
3. **Actions → Scraper agendado** — roda manualmente ou toda segunda 06:00 UTC

Artifacts: JSON e logs para download.

---

## Estrutura

```
opto-review-scraper/
├── scraper/              # Pacote Python
│   ├── main.py
│   ├── config/
│   ├── stores/           # Seletores por loja
│   ├── extractors/
│   ├── utils/
│   └── data/             # Saída JSON (gitignored)
├── requirements.txt
├── iniciar-scraper.ps1
└── .github/workflows/
```

---

## Documentação técnica

Guia completo (pipeline, specs, troubleshooting): [`scraper/README.md`](scraper/README.md).

---

## Licença

Mesmo critério do projeto OPTO Review (TCC).
