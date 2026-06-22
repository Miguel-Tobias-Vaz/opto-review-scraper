# Scraper — guia técnico

Coleta automatizada de produtos na **Kabum**, **Pichau** e **Terabyte** com **Playwright** (Chromium). Este documento é a referência completa do módulo — leia quando for mexer na coleta ou na padronização para recomendação.

---

## Filosofia: qualidade, não quantidade

O objetivo **não** é ter dezenas de campos na ficha. É ter **poucos campos confiáveis** que o algoritmo de recomendação e o comparador consigam usar.

| Princípio | Na prática |
|-----------|------------|
| Menos chaves na saída | `config/recommendation_specs.py` define ~5–7 specs por categoria (marca, modelo + críticos) |
| Só entra o que preenche | Campos vazios **não aparecem** na UI (`getOrderedRecommendationSpecs`) |
| Modo complete para recomendação | Modo `simple` não abre PDP → specs quase só do título |
| Rejeitar lixo cedo | URLs de categoria/banner e títulos genéricos são descartados antes de salvar |
| Título corrige PDP | Se a ficha traz DPI mínimo e o título diz 12000 DPI, fica o maior |

Chaves canônicas permitidas na saída (`especificacoes_padronizadas`):

| Categoria | Campos |
|-----------|--------|
| mouse | marca, modelo, sensor, dpi, peso, conectividade, polling_rate |
| teclado | marca, modelo, switch, formato, conectividade |
| fone_de_ouvido | marca, modelo, conectividade, peso, bateria |
| monitores | marca, modelo, tamanho_tela, resolucao, taxa_atualizacao, painel |
| processadores | marca, modelo, socket, nucleos, frequencia_ghz |
| placa_mae | marca, modelo, socket, formato |
| memorias | marca, modelo, tipo_ddr, capacidade, velocidade_mhz |
| placa_de_video | marca, modelo, vram_gb |
| ssd | marca, modelo, capacidade, formato, velocidade_leitura |
| fonte | marca, modelo, potencia_w, certificacao, formato |

Alinhado ao frontend do OPTO Review (`recommendationSpecs.js` no repositório principal).

---

## Estrutura de pastas

```
scraper/
├── main.py                 # CLI, loops por loja, checkpoint, flush API/JSON
├── config/
│   ├── categories.py       # URLs de listagem (mouse, teclado, …)
│   ├── settings.py         # Timeouts, delays, limites, diretórios
│   └── recommendation_specs.py  # Schema enxuto de saída
├── stores/
│   ├── kabum.py            # Seletores CSS + SPECS_EXTRACTION
│   ├── pichau.py
│   └── terabyte.py
├── extractors/
│   ├── product_list.py     # Cards da vitrine
│   ├── product_details.py  # PDP: preço, imagem, specs brutas
│   ├── specs_parser.py     # Tabelas, dl, texto Chave: valor
│   └── product_record.py   # Contrato do produto + validação de URL
├── scraper/
│   ├── browser.py          # Playwright persistent context
│   ├── navigator.py        # goto, scroll, paginação, bloqueio
│   └── human_behavior.py   # Delays e scroll humanizado
├── utils/
│   ├── normalizer.py       # Nome, preço, aliases, filtros, saída final
│   ├── spec_inference.py   # Preenche specs faltantes a partir do título
│   ├── spec_value_normalize.py  # Peso em gramas, Hz, resolução NxN
│   ├── api_client.py       # POST webhook
│   ├── json_saver.py       # produtos_<loja>.json
│   └── checkpoint.py       # Retomada após interrupção
└── data/
    ├── produtos_kabum.json
    ├── produtos_pichau.json
    ├── produtos_terabyte.json
    └── checkpoints/
```

---

## Pipeline de um produto

```
1. Card na listagem
   → nome, link, preço(s), imagem, esgotado

2. is_valid_product_link + has_minimal_product_fields
   → descarta categoria/banner/título genérico

3. Modo complete: abre PDP → merge_detail_into_base_record
   → especificacoes (dict bruto da loja)

4. normalize_product
   ├── clean_product_name → nome_limpo
   ├── normalize_price_fields
   └── _build_especificacoes_recomendacao:
       ├── normalize_specs        (aliases → chaves canônicas)
       ├── filter_specs_by_category
       ├── merge_specs_from_product_title
       ├── apply_title_precedence  (título > PDP em dpi/resolução/Hz)
       ├── _fill_marca_modelo_from_title
       ├── _promote_wireless_to_conectividade
       ├── filter_specs_for_recommendation
       └── canonicalize_recommendation_specs

5. Flush (~10 itens) → send_products_to_api + JSON local
```

---

## Como executar

### Forma mais fácil (Windows)

| Passo | Comando |
|-------|---------|
| 1ª vez | `.\iniciar-scraper.ps1 -Setup` |
| Sempre | `.\iniciar-scraper.ps1` ou duplo clique em `iniciar-scraper.bat` |

O menu oferece **Teste rápido** (Kabum, 5 produtos/categoria, modo completo) — só apertar **Enter** três vezes.

### Linha de comando (raiz do repo)

Não precisa mais de `PYTHONPATH`:

```powershell
python -m scraper
python -m scraper --store kabum --mode complete --limit 5 --fresh
```

Com parâmetros no script PowerShell:

```powershell
.\iniciar-scraper.ps1 -Store kabum -Mode complete -Limit 5 -Fresh
```

### Linux / macOS

```bash
pip install -r requirements.txt
playwright install chromium
python -m scraper
```

### Argumentos CLI

| Argumento | Valores | Descrição |
|-----------|---------|-----------|
| `--store` | kabum, pichau, terabyte, all | `all` = um processo por loja |
| `--mode` | simple, complete | complete abre PDP (recomendado) |
| `--fresh` | flag | Apaga checkpoint e recomeça |
| `--category` | mouse,teclado,… | Restringe categorias |
| `--limit` | inteiro | Máximo por categoria (`0` = ilimitado) |

Sem `--store` e `--mode`: menu interativo.

### Exemplos

```powershell
# Menu interativo (recomendado)
python -m scraper

# Kabum, completo, 5 por categoria
python -m scraper --store kabum --mode complete --limit 5 --fresh

# Terabyte, completo, 10/cat
python -m scraper --store terabyte --mode complete --limit 10 --fresh
```

---

## Variáveis de ambiente (`scraper/.env`)

| Variável | Obrigatório | Descrição |
|----------|-------------|-----------|
| `API_URL` | Sim | Ex.: `http://localhost:3000/api/webhooks/atualizar-precos` |
| `SCRAPER_API_KEY` | Sim | Idêntica à do `backend/.env` |

Opcionais (ver defaults em `config/settings.py`):

| Variável | Efeito |
|----------|--------|
| `SCRAPER_PRODUCTS_PER_CATEGORY` | Limite padrão por categoria |
| `SCRAPER_PAGE_TIMEOUT_MS` | Timeout de navegação (Terabyte pode precisar mais) |
| `SCRAPER_PDP_MAX_ATTEMPTS` | Tentativas por PDP no modo complete (padrão: 3) |
| `SCRAPER_DEBUG_EXTRACTION=1` | Adiciona `_extracao` local (removido no POST) |

---

## Comportamento por loja

### Kabum e Pichau
- Paginação (`next_page` nos seletores da loja).
- Modo complete: PDP com acordeão/tabela de specs.

### Terabyte
- Scroll infinito na listagem (vários passes até estagnar).
- Checkpoint guarda `scroll_pass`.
- PDP: scroll até seção “Especificações”, tabelas + iframes se necessário.

---

## Integração com o backend

- **URL:** `.../api/webhooks/atualizar-precos`
- **Header:** `x-api-key: SCRAPER_API_KEY`
- **Payload:** array de produtos normalizados (`nome_limpo`, `preco`, `loja`, `link`, `categoria`, `especificacoes_padronizadas`, …)

O backend valida **completude mínima** por categoria (ex.: mouse precisa `dpi` **ou** `sensor`). Se faltar, grava `specs_incompletas: true` dentro de `especificacoes` no banco — o front ignora essa chave na ficha.

---

## Saída em disco

| Arquivo | Conteúdo |
|---------|----------|
| `data/produtos_kabum.json` | Snapshot da última execução Kabum |
| `data/produtos_pichau.json` | Idem Pichau |
| `data/produtos_terabyte.json` | Idem Terabyte |
| `logs/scraper_<loja>.log` | Log textual (+ resumo da coleta no final) |
| Terminal (stdout) | Resumo ao terminar: coletados, specs vazias/incompletas, por categoria |
| `logs/debug/` | HTML/screenshot se captcha/bloqueio |

---

## Onde mexer para cada tipo de problema

| Problema | Onde olhar |
|----------|------------|
| Card não aparece / preço errado | `stores/<loja>.py` seletores + `extractors/product_list.py` |
| Specs vazias na PDP | `stores/<loja>.py` `SPECS_EXTRACTION` + `specs_parser.py` |
| Chave com nome errado (ex.: “Fabricante” → marca) | `utils/normalizer.py` → `SPEC_ALIASES` |
| Campo não entra na recomendação | `config/recommendation_specs.py` |
| Valor numérico feio (peso, Hz) | `utils/spec_value_normalize.py` |
| Inferência do título fraca | `utils/spec_inference.py` |
| URL de categoria entrando como produto | `extractors/product_record.py` → `is_valid_product_link` |
| Envio à API falha | `utils/api_client.py` + `SCRAPER_API_KEY` / `API_URL` |

---

## Checklist antes de confiar nos dados para recomendação

- [ ] Rodou com `--mode complete`
- [ ] Backend no ar e webhook retornando `200`
- [ ] Amostra manual: mouse com `sensor` ou `dpi`, fonte com `potencia_w`, RAM com `tipo_ddr` + `capacidade`
- [ ] JSON sem entradas com título “Processadores Intel” / link de categoria
- [ ] Revisar logs `[webhook] specs_incompletas` no backend

---

## Melhorias recentes (padronização)

- Schema enxuto em `recommendation_specs.py` (removidos material, dimensões, conectividade de GPU, etc. quando quase sempre vazios).
- Validação de URL e título genérico em `product_record.py`.
- Inferência de título ampliada (teclado, headset, placa-mãe, monitor).
- `apply_title_precedence`: título vence PDP em DPI/resolução/Hz quando o valor da ficha é menor.
- `marca`/`modelo` propagados do título e do topo do payload.
- `guess_brand` com word boundary (evita match parcial dentro de outra palavra).

---

## Troubleshooting

| Sintoma | Causa provável | Ação |
|---------|----------------|------|
| Specs `{}` | Modo simple ou URL inválida | Usar `--mode complete`; checar link no JSON |
| Timeout na PDP | Pagina lenta ou rede | `SCRAPER_PAGE_TIMEOUT_MS`; retentativas: `SCRAPER_PDP_MAX_ATTEMPTS` (padrao 3) |
| Captcha / bloqueio | Muitas execuções | `HEADLESS=False` em settings; cooldown; menos paralelo |
| API 401 | Chaves diferentes | Alinhar `SCRAPER_API_KEY` scraper ↔ backend |
| Preço errado Kabum | Parcela no título | Já tratado em `normalize_price_fields` |
| DPI/resolução incoerentes | PDP com mínimo | `apply_title_precedence` corrige se título for explícito |

---

## Rodar de graça

### 1. GitHub Actions (recomendado se o repo for publico)

**Custo:** R$ 0 em repositorio **publico** (runners padrao ilimitados).  
Em repo **privado:** ~2000 min/mes gratis — use `--limit 1` ou poucas categorias.

Ja existe o workflow `.github/workflows/scraper-schedule.yml`:

| Quando | O que faz |
|--------|-----------|
| Segunda 06:00 UTC | Kabum, modo complete, 2 produtos/categoria |
| Manual | Actions → **Scraper agendado** → **Run workflow** |

**Configurar uma vez** (Settings → Secrets and variables → Actions):

| Secret | Valor |
|--------|--------|
| `SCRAPER_API_URL` | URL do webhook, ex. `https://seu-app.vercel.app/api/webhooks/atualizar-precos` |
| `SCRAPER_API_KEY` | Mesma chave do `backend` |

Sem secrets o scraper ainda roda e gera **artifacts** (JSON + log) para download na aba Actions.

Variaveis de CI (automaticas no workflow): `SCRAPER_CI=1`, headless, delays menores.

### 2. Seu PC + Agendador do Windows (100% gratis)

1. `.\iniciar-scraper.ps1 -Setup` (uma vez)
2. Abra **Agendador de Tarefas** → Criar tarefa basica
3. Acao: Iniciar programa  
   - Programa: `powershell.exe`  
   - Argumentos: `-ExecutionPolicy Bypass -File "C:\caminho\opto-review\iniciar-scraper.ps1" -Store kabum -Mode complete -Limit 5 -Fresh`
4. Marque “Executar mesmo se usuario nao estiver conectado” se quiser rodar a noite

O PC precisa estar ligado na hora marcada.

### 3. Oracle Cloud Always Free (VPS gratis para sempre)

- Crie uma VM **Ampere** (Always Free) em [cloud.oracle.com](https://cloud.oracle.com)
- Instale Python, clone o repo, `pip install -r scraper/requirements.txt`, `playwright install chromium`
- Cron Linux: `0 6 * * * cd /opt/opto-review && SCRAPER_CI=1 python -m scraper --store kabum --mode complete --limit 5 --fresh`

Exige configuracao inicial (~30 min), mas roda 24/7 sem depender do seu PC.

### Por que nao Vercel?

Vercel e serverless (segundos por request). O scraper abre Chromium e roda **minutos**. Use Vercel para **backend/frontend**; o scraper fica no GitHub Actions, no seu PC ou numa VPS gratis.

---

## Dependências

- Python 3 + Playwright (`playwright install chromium`)
- Requirements na raiz: `requirements.txt`
- Local: navegador visivel por padrao. CI/GitHub Actions: headless automatico (`CI=true` ou `SCRAPER_HEADLESS=1`)
