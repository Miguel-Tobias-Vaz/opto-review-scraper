STORE_NAME = "pichau"

PRODUCT_SELECTORS = {
    # LISTAGEM — produtos podem ser /produto/... ou slug longo na raiz (article)
    "product_card": "a[href*='/produto/'], a[href*='/produtos/'], article a[href^='/'], .mui-1ametm3-product_item a",
    "list_name": "h2",
    "list_image": "article img[src], img[src*='pichau'], img[src]",
    "list_price": "div.mui-12athy2-price_vista",
    "list_old_price": "span.mui-3ij2mi-strikeThrough",

    # PÁGINA DO PRODUTO
    "product_name": "h1[data-cy='product-page-title'], h1",
    "product_image": "meta[property='og:image']",
    "detail_price": "div.mui-1jk88bq-price_vista-extraSpacePriceVista",
    "detail_total_price": "div.mui-7ie9un-price_total",

    # PAGINAÇÃO
    "next_page": "button[aria-label='Go to next page'], button[aria-label*='next page'], .MuiPagination-root button[aria-label*='next']",

    # ESTOQUE
    "stock_check": "text=Indisponível, text=Esgotado, text=Sem estoque, text=Produto indisponível",
}

# INFORMAÇÕES ADICIONAIS: table.table-specification (th/td) pode ficar fora do card principal;
# merge_all_root_selectors evita retorno antecipado só com a maior tabela e perder a outra.
SPECS_EXTRACTION = {
    "merge_all_root_selectors": True,
    "min_keys_before_accordion": 6,
    "min_keys_after_open": 3,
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