import logging

# Logging is configured once, by the application (back-end/app/core/logging_config.py). A library package must
# not call logging.basicConfig: it used to set the root logger to ERROR for the whole process.
logger = logging.getLogger(__name__)


class ProductInfo:
    def __init__(self, url, price, is_on_sale, price_on_sale, is_available, title, size_text=None, sold_by_weight=None, ratio=None):
        self.url = url
        self.price = price
        self.is_on_sale = is_on_sale
        self.price_on_sale = price_on_sale
        self.is_available = is_available
        self.title = title
        # structured size data when the store gives it (E2.5): the displayed size ("0,95л"), whether the product is sold by
        # weight (the price is per kilogram) and the unit of the price ("шт", "кг"); None when the store says nothing
        self.size_text = size_text
        self.sold_by_weight = sold_by_weight
        self.ratio = ratio

    def to_dict(self):
        return {
            "url": self.url,
            "price": self.price,
            "is_on_sale": self.is_on_sale,
            "price_on_sale": self.price_on_sale,
            "is_available": self.is_available,
            "title": self.title,
            "size_text": self.size_text,
            "sold_by_weight": self.sold_by_weight,
            "ratio": self.ratio,
        }

    def __str__(self):
        return str(self.to_dict())
