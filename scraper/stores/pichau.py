STORE_NAME = "pichau"

PRODUCT_SELECTORS = {
    # LISTAGEM — o card é <a data-cy="list-product"> e o href é o slug na raiz
    # (não existe /produto/ na vitrine atual; os demais são fallback histórico)
    "product_card": (
        "a[data-cy='list-product'], "
        "a[href*='/produto/'], a[href*='/produtos/'], "
        "article a[href], [class*='product'] a[href], [data-cy*='product'] a"
    ),
    "list_name": "h2, [class*='productName'], [class*='product-name']",
    "list_image": "article img[src], img[src*='pichau'], img[src]",
    "list_price": (
        "[class*='price_vista'], [class*='priceVista'], "
        "[class*='price-vista']"
    ),
    "list_old_price": "[class*='strikeThrough'], [class*='old-price'], s, del",

    # PÁGINA DO PRODUTO
    "product_name": "h1[data-cy='product-page-title'], h1",
    "product_image": "meta[property='og:image']",
    "detail_price": (
        "[class*='price_vista'], [class*='priceVista'], "
        "[class*='PriceVista']"
    ),
    "detail_total_price": "[class*='price_total'], [class*='priceTotal']",

    # PAGINAÇÃO — MUI usa <a>, e ir direto para ?page=N por URL é redirecionado
    # para a página 1: só o clique (roteamento client-side) avança.
    "next_page": (
        "a[aria-label='Go to next page'], button[aria-label='Go to next page'], "
        "a[aria-label*='next page'], button[aria-label*='next page'], "
        ".MuiPagination-root a[aria-label*='next'], .MuiPagination-root button[aria-label*='next']"
    ),

    # ESTOQUE (PDP) — botão cinza "ESGOTADO" / texto "PRODUTO INDISPONÍVEL"
    # (vírgulas em text= não funcionam bem no query_selector; usamos lista no extractor)
    "stock_check": (
        "button:has-text('ESGOTADO'), "
        "button:has-text('PRODUTO INDISPONÍVEL'), "
        "[class*='outOfStock'], [class*='out-of-stock'], "
        "[class*='soldOut'], [class*='sold-out'], "
        "[data-cy*='unavailable'], [data-cy*='out-of-stock']"
    ),
}

# INFORMAÇÕES ADICIONAIS: table.table-specification (th/td) pode ficar fora do card principal;
# merge_all_root_selectors evita retorno antecipado só com a maior tabela e perder a outra.
SPECS_EXTRACTION = {
    "merge_all_root_selectors": True,
    "min_keys_before_accordion": 6,
    "min_keys_after_open": 3,
    "scroll_to_texts": [
        "Especificações",
        "Especificações Técnicas",
        "Informações Técnicas",
        "Ficha Técnica",
    ],
    "wait_selectors": ["table tbody tr"],
    # Ordem: fallbacks genéricos primeiro; tabelas finas por último (merge sobrescreve chaves repetidas).
    "root_selectors": [
        "section:has(> table)",
        "div[class*='specification']:has(table)",
        "[data-cy='product-specifications']",
        "div.description-rich-text-product",
        "table.table-specification",
    ],
}

STOCK_KEYWORDS = [
    "esgotado",
    "produto indisponível",
    "produto indisponivel",
    "indisponível",
    "indisponivel",
    "sem estoque",
]


def normalize_link(link: str) -> str:
    if not link:
        return link
    if link.startswith("/"):
        return "https://www.pichau.com.br" + link
    return link