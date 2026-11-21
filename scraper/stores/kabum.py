STORE_NAME = "kabum"

PRODUCT_SELECTORS = {
    # LISTAGEM
    "product_card": "a.productLink[href*='/produto/'], a[href*='/produto/']",
    "list_name": "span.nameCard",
    "list_image": "img[src*='images.kabum.com.br'], .imageCard img[src], a.productLink img[src], img[src*='kabum']",
    "list_price": "span.priceCard, span.sc-57f0fd6e-2.cPTxjl.priceCard",
    "list_old_price": "span.oldPriceCard, span.sc-57f0fd6e-1.OButL.oldPriceCard",

    # PÁGINA DO PRODUTO
    "product_name": "h1",
    "product_image": "meta[property='og:image']",
    "description": "#description",
    "detail_price": "h4.text-4xl.text-secondary-500.font-bold",
    "detail_old_price": "span.line-through",

    # PAGINAÇÃO
    "next_page": "ul.pagination a.nextLink[rel='next'], ul.pagination li.next a.nextLink, a.nextLink[rel='next']",

    # ESTOQUE
    "stock_check": "text=Esgotado, text=Indisponível, text=Sem estoque",
}

# PDP: acordeão Radix "Informações Técnicas" + texto Chave: valor / <strong> + próximo <p> + InfoPeso
SPECS_EXTRACTION = {
    "skip_full_page_specs_merge": True,
    "merge_all_root_selectors": True,
    "min_keys_before_accordion": 3,
    "min_keys_after_open": 2,
    "scroll_to_texts": [
        "Informações Técnicas",
        "INFORMAÇÕES TÉCNICAS",
        "Informações técnicas",
        "Ficha Técnica",
        "Especificações",
    ],
    "accordion_selectors": [
        '[data-testid="technicalInfoSection"] button',
        '#technicalInfoSection button',
        'button:has-text("Informações Técnicas")',
    ],
    "wait_selectors": [
        '[data-testid="technicalInfoSection"] [role="region"]',
        '#technicalInfoSection',
    ],
    "root_selectors": [
        '[data-testid="technicalInfoSection"]',
        '#technicalInfoSection',
    ],
}

STOCK_KEYWORDS = [
    "esgotado",
    "indisponível",
    "indisponivel",
    "sem estoque",
    "avise-me",
    "avise me",
]


def normalize_link(link: str) -> str:
    if not link:
        return link
    if link.startswith("/"):
        return "https://www.kabum.com.br" + link
    return link