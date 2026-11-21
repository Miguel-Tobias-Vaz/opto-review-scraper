from urllib.parse import parse_qs, unquote, urlparse

STORE_NAME = "terabyte"

PRODUCT_SELECTORS = {
    # LISTAGEM
    "product_card": "a[href*='/produto/']",
    "list_name": ".prod-name, .nome-produto, [class*='prod-name'], [class*='nome-produto']",
    "list_image": "img[src*='terabyteshop'], .tbt_img img[src], [class*='prod-img'] img[src], img[src]",
    # Preço costuma ficar fora do <a>; o container do card deve incluir estes nós
    "list_price": ".val-prod, .prod-new-val, .preco-por, .precoPor, .preco-vista, [class*='val-prod']",
    "list_old_price": ".val-old, .prod-old-val, .preco-old, .precoDe, [class*='val-old']",

    # PÁGINA DO PRODUTO
    "product_name": "h1",
    "product_image": "meta[property='og:image']",
    "description": "[class*='descri' i]",
    "price": ".val-prod, .prod-new-val, .preco, .price, [data-testid*='price']",
    "old_price": ".val-old, .prod-old-val, .preco-old, .old-price, .price-old, [data-testid*='old']",

    # SPECS
    "spec_table": "table",

    # PAGINAÇÃO
    # A vitrine não tem paginação numerada: o próximo lote vem do botão
    # "CLIQUE PARA VER MAIS PRODUTOS".
    "next_page": (
        "a.btn-pdmore, a.tfv2-more, a[class*='pdmore'], "
        "a[rel='next'], a[aria-label*='Próx'], a[title*='Próx'], "
        "a:has-text('Próxima'), button:has-text('Próxima')"
    ),

    # ESTOQUE (um seletor por vez no Playwright)
    "stock_check": "div.tbt_esgotado",
}

# PDP: após abrir “Especificações”, esperar linhas de tabela e limitar parse ao container da ficha.
SPECS_EXTRACTION = {
    "always_open_accordion": True,
    "min_keys_before_accordion": 4,
    "min_keys_after_open": 3,
    "scroll_to_texts": [
        "ESPECIFICAÇÕES TÉCNICAS",
        "ESPECIFICAÇÕES",
        "Especificações",
        "Ficha Técnica",
        "Informações Técnicas",
    ],
    "accordion_selectors": [
        "button:has-text('ESPECIFICAÇÕES TÉCNICAS')",
        "a:has-text('ESPECIFICAÇÕES TÉCNICAS')",
        "a[href='#esptec']",
        "a.accordion-toggle[href*='esptec']",
        "a:has-text('Especificações Técnicas')",
        "[data-bs-toggle='tab'][href*='especific']",
        "a[href*='#especific']",
        "#tab-especificacoes",
    ],
    "wait_selectors": [
        "table tbody tr",
        "table tr:has(th)",
        "main table tbody tr",
        ".table-specifications tbody tr",
    ],
    "root_selectors": [
        "#collapseEspecificacoes",
        "#collapse-especificacoes",
        "#product-tab-especificacoes",
        "div[id*='especificac'][id*='collapse']",
        "div.tab-pane.active:has(table)",
        "div.product-specifications",
        "section.product-specifications",
        "div[class*='especificacao']:has(table)",
        "div.technical-specifications",
    ],
}

STOCK_KEYWORDS = [
    "esgotado",
    "indisponível",
    "indisponivel",
    "avise-me",
    "avise me",
    "sem estoque",
    "todos vendidos",
]


def normalize_link(link: str) -> str:
    if not link:
        return link
    if link.startswith("/"):
        link = "https://www.terabyteshop.com.br" + link

    lowered = link.lower()
    if "banner.php" in lowered or "/content/banner" in lowered:
        try:
            parsed = urlparse(link)
            qs = parse_qs(parsed.query)
            inner = qs.get("url", [None])[0]
            if inner:
                inner = unquote(inner.strip())
                if inner.startswith("/"):
                    inner = "https://www.terabyteshop.com.br" + inner
                return normalize_link(inner)
        except Exception:
            pass

    return link