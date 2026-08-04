# Mapa de migração — scraper → Opto original

Gerado a partir do OpenAPI dos dois projetos (projetos **diferentes**).

## Visão geral

| Lado | Papel | Tabelas relevantes |
|---|---|---|
| **Origem** (scraper atual) | dados flat por anúncio | `produtos`, `precos_historico` |
| **Destino** (Opto original) | catálogo normalizado + preço por loja | `produtos`, `precos`, `scraper_latest`, `categorias`, `fabricantes`, `specs_tecnicas` |

O Opto **já tem** uma mesa de staging (`scraper_latest`) cujo `payload` guarda o JSON do scraper. A migração correta é:

1. Carregar/atualizar `scraper_latest` (1 linha por loja+URL)
2. Upsertar `produtos` canônicos (1 produto lógico)
3. Upsertar `precos` (1 preço por loja/URL)
4. (Opcional) popular `specs_tecnicas` a partir de `especificacoes_padronizadas`

**Não migrar** neste corte: `usuarios`, `recomendacoes`, `itens_recomendacao`, `usuario_favoritos`, `glossario`, `compatibilidade`.

---

## Contagens atuais no Opto (antes da substituição)

| Tabela | Linhas |
|---|---|
| `produtos` | 30 |
| `precos` | 30 |
| `scraper_latest` | 30 |
| `categorias` | 24 |
| `fabricantes` | 48 |
| `specs_tecnicas` | 0 |

---

## 1) Staging — `scraper_latest`

| Origem (scraper `produtos`) | Destino `scraper_latest` | Transformação |
|---|---|---|
| `loja` + `link` | `unique_key` | `f"{loja}|{link_normalizado}"` |
| `loja` | `nome_loja` | `kabum→Kabum`, `pichau→Pichau`, `terabyte→Terabyte` |
| `link` | `url_produto` | link normalizado |
| `nome_limpo` / `nome_original` | `nome` | preferir `nome_limpo` |
| `categoria_display` / `categoria` | `categoria` | preferir display |
| `preco` | `preco` | direto |
| row inteira | `payload` | JSON do produto scraper |
| `coletado_em` | `first_seen_at` / `last_seen_at` | first = min existente; last = coletado_em |
| — | `id_latest` | serial do Opto (não enviar no insert se auto) |

Conflito: `unique_key` (ou upsert por essa chave se houver unique index).

---

## 2) Catálogo — `produtos` (Opto)

Um produto canônico **não** é 1:1 com anúncio de loja. Agrupar por:
- preferência: `grupo_produto` (se existir na origem)
- fallback: `marca` + `modelo` + categoria
- fallback final: URL “principal” (menor preço / primeira vista)

| Origem (scraper) | Destino Opto `produtos` | Transformação |
|---|---|---|
| `nome_limpo` | `nome` | direto |
| `marca` / specs.marca | `id_fabricante` | lookup/create em `fabricantes.nome` |
| `categoria` / `categoria_display` | `id_categoria` | lookup em `categorias.nome` (mapa de aliases abaixo) |
| `modelo` / specs.modelo | `modelo` | direto |
| `imagem_url` | `imagem_url` | direto |
| `especificacoes_padronizadas` | `especificacoes` | JSONB (+ pode embutir `preco_sem_desconto`) |
| `preco` (mínimo entre lojas) | `preco_base` | min dos anúncios do grupo |
| — | `price_low` | igual a `preco_base` inicialmente |
| — | `descricao` | null |
| — | `data_lancamento` | null |
| — | `score_*` | null / defaults Opto |
| `id` (uuid texto) | — | **não** usar como `id_produto` (Opto usa integer serial) |

---

## 3) Preços por loja — `precos`

| Origem (scraper) | Destino Opto `precos` | Transformação |
|---|---|---|
| produto canônico resolvido | `id_produto` | FK após upsert em `produtos` |
| `loja` | `nome_loja` | Kabum/Pichau/Terabyte |
| `preco` | `preco` | direto |
| `link` | `url_produto` | link normalizado |
| `coletado_em` | `data_ultima_verificacao` | direto |
| — | `id_preco` | serial |

Conflito lógico: (`id_produto`, `nome_loja`) ou `url_produto`.

`precos_historico` da origem **não** tem equivalente 1:1 no Opto. Histórico antigo do Opto será substituído; novas coletas recriam via `precos.data_ultima_verificacao` / reinserts.

---

## 4) Specs — `specs_tecnicas` (opcional, fase 2)

| Origem `especificacoes_padronizadas` | Destino `specs_tecnicas` |
|---|---|
| socket / soquete | `socket` |
| nucleos / cores | `nucleos` |
| tdp | `tdp_w` |
| vram | `vram_gb` |
| frequencia / mhz | `frequencia_mhz` |
| fator_forma / form_factor | `fator_forma` |
| potencia / watts | `potencia_w` |
| chipset | `chipset` |
| tipo_memoria | `tipo_memoria` |
| capacidade | `capacidade` |
| comprimento | `comprimento_mm` |
| suporte_gpu | `suporte_gpu_mm` |

Só popular quando o campo existir e for parseável. Hoje Opto tem **0** linhas nessa tabela.

---

## 5) Mapa de categorias (aliases)

Opto tem nomes duplicados (ex.: `Teclado` e `teclado`). Preferir o **rótulo canônico** (Title Case) quando existir.

| Scraper `categoria` | Opto `categorias.nome` preferido |
|---|---|
| `teclado` | `Teclado` |
| `mouse` | `Mouse` |
| `monitor` / `monitores` | `Monitor` |
| `headset` / `fone_de_ouvido` | `Headset` |
| `placa_de_video` | `Placa de Vídeo` |
| `placa_mae` | `Placa Mãe` |
| `processador` / `processadores` | `Processador` |
| `memoria` / `memorias` | `Memória RAM` |
| `ssd` / `armazenamento` | `Armazenamento` / `ssd` |
| `fonte` | `Fonte` |
| `gabinete` | `Gabinete` |
| `cooler` | `Cooler` |
| `microfone` | `Microfone` |
| `controle` | `Controle` |

Se não houver match: **criar** categoria nova com `categoria_display`.

---

## 6) Lojas

| Scraper `loja` | Opto `nome_loja` |
|---|---|
| `kabum` | `Kabum` |
| `pichau` | `Pichau` |
| `terabyte` | `Terabyte` |

---

## 7) Campos da origem sem destino direto

| Origem | Destino | Ação |
|---|---|---|
| `listing_hash` | — | guardar só dentro de `scraper_latest.payload` |
| `grupo_produto` | agrupamento lógico | usar para merge em `produtos`; não há coluna |
| `disponivel` | — | se `false`, não sobe preço ativo / marca payload |
| `tem_desconto`, `desconto_percentual` | — | payload + opcionalmente em `especificacoes` |
| `tipo_categoria` | — | payload |
| `created_at` / `updated_at` | — | ignorar (Opto não tem) |
| `precos_historico` | — | não migrar nesta fase |

---

## 8) Estratégia de substituição (decidida)

1. Backup de `produtos`, `precos`, `scraper_latest` (JSON local)
2. Wipe controlado **nessa ordem**: `precos` → `specs_tecnicas` → `scraper_latest` → (produtos só se sem FKs órfãs de favoritos/recomendações; senão upsert sem wipe total de `produtos`)
3. Carga: `scraper_latest` + upsert `produtos`/`precos`
4. Cutover: scraper passa a gravar no Opto via adapter (não no schema flat antigo)

> Atenção: existem FKs de `usuario_favoritos` / `itens_recomendacao` → `produtos`. Wipe total de `produtos` exige limpar/ajustar esses vínculos antes. Preferência segura: **substituir `precos` + `scraper_latest` e upsert `produtos`**, sem apagar IDs ainda referenciados.

---

## Status

Migração executada. O scraper e o dashboard usam o Supabase Opto (`SUPABASE_SCHEMA=opto`).
O projeto Supabase de teste antigo pode ser apagado no painel da Supabase e os secrets
`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` do GitHub Actions devem apontar para o Opto.
