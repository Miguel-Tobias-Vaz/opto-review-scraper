import json
import logging
import os


def save_products(products, output_file: str):
    try:
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(products, f, ensure_ascii=False, indent=4)

        logging.info(f"{len(products)} produtos salvos em {output_file}")

    except Exception as e:
        logging.error(f"Erro ao salvar produtos (append): {e}")
        print("SALVANDO EM:", output_file)
        print("QTD PRODUTOS RECEBIDOS:", len(products))