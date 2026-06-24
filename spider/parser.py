# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup


logger = logging.getLogger(__name__)


class Parser:
    def __init__(self, selectors=None):
        self.selectors = selectors or {}

    def parse(self, html, site_config):
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        selectors = site_config.get("selectors", {})
        product_selector = selectors.get("product", ".product-item, .plan, .pricing-table")

        product_elements = soup.select(product_selector)
        if not product_elements:
            product_elements = soup.find_all(
                ["tr", "li", "div"],
                class_=lambda value: value and (
                    "plan" in value.lower() or
                    "product" in value.lower() or
                    "pricing" in value.lower()
                )
            )

        products = []
        seen = set()
        for element in product_elements:
            try:
                product = self._parse_product(element, selectors, site_config)
                if product and product.get("name"):
                    signature = (
                        product.get("site_id"),
                        product.get("name"),
                        product.get("price"),
                        product.get("billing_cycle"),
                        product.get("cpu"),
                        product.get("ram"),
                        product.get("disk"),
                        product.get("bandwidth"),
                        product.get("location")
                    )
                    if signature not in seen:
                        seen.add(signature)
                        products.append(product)
            except Exception as error:
                logger.debug("Parse product failed: %s", error)

        return products

    def _parse_product(self, element, selectors, site_config):
        product = {
            "site_id": site_config.get("id"),
            "site_name": site_config.get("name"),
            "name": "",
            "price": 0.0,
            "currency": "USD",
            "billing_cycle": "",
            "cpu": "",
            "ram": "",
            "disk": "",
            "bandwidth": "",
            "location": "",
            "link": ""
        }

        name_selector = selectors.get("name", "h3, .plan-name, .title")
        product["name"] = self._extract_text(element, name_selector)
        if not product["name"]:
            product["name"] = self._extract_text(element, "h1, h2, h3, h4, strong, .title, .name")

        price_selector = selectors.get("price", ".price, .amount")
        price_text = self._extract_text(element, price_selector)
        if price_text:
            price_info = self._parse_price(price_text)
            product["price"] = price_info["price"]
            product["currency"] = price_info["currency"]
            product["billing_cycle"] = price_info["billing_cycle"]

        for spec in ["cpu", "ram", "disk", "bandwidth", "location"]:
            selector = selectors.get(spec, ".{0}, .spec-{0}".format(spec))
            product[spec] = self._extract_text(element, selector)

        link_selector = selectors.get("link", "a")
        href = self._extract_attr(element, link_selector, "href")
        if href:
            product["link"] = urljoin(site_config.get("url", ""), href)

        return product

    def _extract_text(self, element, selector):
        node, mode = self._select_one(element, selector)
        if node is None:
            return ""
        if mode == "attr":
            return self._clean_text(node.get("value", ""))
        return self._clean_text(node.get_text())

    def _extract_attr(self, element, selector, default_attr):
        node, mode = self._select_one(element, selector)
        if node is None:
            return ""
        if mode == "attr":
            return self._clean_text(node.get("value", ""))
        return self._clean_text(node.get(default_attr, ""))

    def _select_one(self, element, selector):
        selector = (selector or "").strip()
        if not selector:
            return None, "text"

        match = re.search(r"::attr\(([^)]+)\)\s*$", selector)
        if match:
            attr_name = match.group(1).strip()
            css_selector = selector[:match.start()].strip() or "*"
            node = self._safe_select_one(element, css_selector)
            if node is None:
                return None, "attr"
            return {"value": node.get(attr_name, "")}, "attr"

        if selector.endswith("::text"):
            css_selector = selector[:-6].strip() or "*"
            node = self._safe_select_one(element, css_selector)
            return node, "text"

        node = self._safe_select_one(element, selector)
        return node, "text"

    def _safe_select_one(self, element, selector):
        try:
            return element.select_one(selector)
        except Exception:
            fallback = selector.split(",", 1)[0].strip()
            if fallback and fallback != selector:
                try:
                    return element.select_one(fallback)
                except Exception:
                    return None
            return None

    def _clean_text(self, text):
        if not text:
            return ""
        return re.sub(r"\s+", " ", text).strip()

    def _parse_price(self, text):
        result = {"price": 0.0, "currency": "USD", "billing_cycle": ""}
        if not text:
            return result

        patterns = [
            r"[\$\u20ac\u00a3\u00a5]\s*([\d,]+(?:\.\d+)?)",
            r"([\d,]+(?:\.\d+)?)\s*[\$\u20ac\u00a3\u00a5]",
            r"([\d,]+(?:\.\d+)?)\s*/\s*mo",
            r"([\d,]+(?:\.\d+)?)"
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                continue
            try:
                result["price"] = float(match.group(1).replace(",", ""))
                break
            except ValueError:
                continue

        if "$" in text:
            result["currency"] = "USD"
        elif "\u20ac" in text:
            result["currency"] = "EUR"
        elif "\u00a3" in text:
            result["currency"] = "GBP"
        elif "\u00a5" in text:
            result["currency"] = "JPY"

        cycle_patterns = [
            (r"/(?:\s*)mo\b|/(?:\s*)month\b|\bmonthly\b|\bper month\b", "monthly"),
            (r"/(?:\s*)qtr\b|\bquarterly\b|\bper quarter\b|\bquarter\b", "quarterly"),
            (r"/(?:\s*)yr\b|/(?:\s*)year\b|\byearly\b|\bannually\b|\bper year\b", "yearly"),
            (r"/(?:\s*)wk\b|/(?:\s*)week\b|\bweekly\b|\bper week\b", "weekly"),
            (r"/(?:\s*)day\b|\bdaily\b|\bper day\b", "daily")
        ]
        for pattern, cycle in cycle_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                result["billing_cycle"] = cycle
                break

        return result
