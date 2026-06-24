# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup


# Rabisu pricing cards expose localized display prices on data-* attributes, while
# the order button keeps the canonical product price and currency. Prefer the
# canonical values so localized exchange-rate rendering does not pollute storage.
CYCLE_DEFINITIONS = [
    ("monthly", "data-monthly", "monthly", "月付"),
    ("quarterly", "data-quarterly", "quarterly", "季付"),
    ("semiannually", "data-semiannually", "semiannually", "半年付"),
    ("annually", "data-annually", "annually", "年付"),
]

OUT_OF_STOCK_KEYWORDS = (
    "sold out",
    "out of stock",
    "unavailable",
    "缺货",
    "售罄",
)


def crawl_site(fetcher, parser, site):
    url = site.get("url") or "https://www.rabisu.com/zh/vps"
    html = fetcher.fetch(url)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    site_meta = _extract_site_metadata(soup)
    products = []
    for card in soup.select(".vps-package-item"):
        products.extend(_parse_card(card, site, url, site_meta))
    return products


def _parse_card(card, site, page_url, site_meta):
    name = _normalize_name(_text(card.select_one(".vps-package-name")))
    if not name:
        return []

    specs = _extract_specs(card)
    cpu = specs.get("cpu", "")
    ram = specs.get("ram", "")
    disk = specs.get("disk", "")

    button = card.select_one(".vps-order-btn")
    base_url = (button.get("data-base-url") or "").strip() if button else ""
    availability_status = _extract_availability_status(button)

    price_block = card.select_one(".vps-price-block")
    cycle_prices = _extract_cycle_prices(price_block, button)
    currency = _extract_button_currency(button) or _extract_currency(
        _text(price_block) or _text(card.select_one(".price-display")) or _text(card)
    )

    products = []
    for _display_cycle, attr_name, billing_param, cycle_label in CYCLE_DEFINITIONS:
        price = cycle_prices.get(attr_name)
        if price is None:
            continue

        link = _build_cycle_link(page_url, base_url, billing_param)
        products.append({
            "site_id": site.get("id"),
            "site_name": site.get("name"),
            "name": _format_cycle_name(name, cycle_label),
            "price": price,
            # Keep the real payment term in billing_cycle. The frontend can show
            # Rabisu as "monthly equivalent + actual term".
            "billing_cycle": billing_param,
            "currency": currency,
            "cpu": cpu,
            "ram": ram,
            "disk": disk,
            "bandwidth": site_meta.get("bandwidth", ""),
            "location": site_meta.get("location", ""),
            "availability_status": availability_status,
            "link": link,
        })

    if products:
        return products

    fallback_price_text = " ".join(_text(node) for node in card.select(".price-display, .price-period"))
    fallback_price = _extract_price(fallback_price_text)
    if not fallback_price:
        return []

    return [{
        "site_id": site.get("id"),
        "site_name": site.get("name"),
        "name": name,
        "price": fallback_price,
        "currency": currency,
        "billing_cycle": _extract_billing_cycle(fallback_price_text),
        "cpu": cpu,
        "ram": ram,
        "disk": disk,
        "bandwidth": site_meta.get("bandwidth", ""),
        "location": site_meta.get("location", ""),
        "availability_status": availability_status,
        "link": _build_cycle_link(page_url, base_url, ""),
    }]


def _extract_site_metadata(soup):
    locations = _extract_locations(soup)
    return {
        "location": _summarize_locations(locations),
        "bandwidth": _extract_bandwidth(soup),
    }


def _text(node):
    if node is None:
        return ""
    return " ".join(node.stripped_strings)


def _normalize_name(text):
    return _normalize_spaces((text or "").replace("Ayd谋n", "Aydın"))


def _extract_specs(card):
    specs = {}
    for node in card.select(".vps-spec-item"):
        label = _normalize_spaces(_text(node.select_one(".spec-label"))).lower()
        value = _normalize_spaces(_text(node.select_one(".spec-value")))
        if not label or not value:
            continue
        if "cpu" in label:
            specs["cpu"] = value
        elif "ram" in label:
            specs["ram"] = value
        elif "nvme" in label or "ssd" in label or "disk" in label:
            specs["disk"] = value
    return specs


def _extract_availability_status(button):
    if button is None:
        return "unknown"

    button_text = _text(button).lower()
    button_class = " ".join(button.get("class", [])).lower()
    disabled_flag = button.has_attr("disabled") or button.get("aria-disabled") == "true"
    haystack = " ".join([button_text, button_class])
    if disabled_flag or any(keyword in haystack for keyword in OUT_OF_STOCK_KEYWORDS):
        return "out_of_stock"
    return "in_stock"


def _extract_price(text):
    price = _parse_price_value(text)
    return price if price is not None else 0.0


def _extract_currency(text):
    normalized = (text or "").upper()
    if "CNY" in normalized or "¥" in text or "￥" in text or "楼" in text:
        return "CNY"
    if "$" in text:
        return "USD"
    if "EUR" in normalized or "€" in text:
        return "EUR"
    return "USD"


def _extract_billing_cycle(text):
    normalized = (text or "").lower()
    if "/mo" in normalized or "month" in normalized or "monthly" in normalized or "/月" in text:
        return "monthly"
    if "/quarter" in normalized or "quarterly" in normalized or "/季" in text:
        return "quarterly"
    if "/semi" in normalized or "semiannually" in normalized or "semi-annually" in normalized or "/半年" in text:
        return "semiannually"
    if "/year" in normalized or "yearly" in normalized or "annual" in normalized or "/年" in text:
        return "annually"
    return ""


def _extract_button_currency(button):
    if button is None:
        return ""
    currency = (button.get("data-currency") or "").strip().upper()
    return currency or ""


def _extract_cycle_prices(price_block, button=None):
    canonical_prices = _extract_canonical_cycle_prices(price_block, button)
    if canonical_prices:
        return canonical_prices

    if price_block is None:
        return {}

    prices = {}
    for _display_cycle, attr_name, _billing_param, _cycle_label in CYCLE_DEFINITIONS:
        raw_value = price_block.get(attr_name)
        price = _parse_price_value(raw_value)
        if price is None:
            continue
        prices[attr_name] = price
    return prices


def _extract_canonical_cycle_prices(price_block, button):
    if button is None:
        return {}

    base_price = _parse_price_value(button.get("data-price"))
    if base_price is None:
        return {}

    prices = {}
    for _display_cycle, attr_name, _billing_param, _cycle_label in CYCLE_DEFINITIONS:
        discount_attr = attr_name.replace("data-", "data-discount-", 1)
        discount = 0.0
        if price_block is not None:
            parsed_discount = _parse_price_value(price_block.get(discount_attr))
            if parsed_discount is not None:
                discount = parsed_discount
        prices[attr_name] = round(base_price * (100.0 - discount) / 100.0, 2)
    return prices


def _parse_price_value(value):
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    normalized = text.replace(" ", "")

    if "," in normalized and "." in normalized:
        if normalized.rfind(",") > normalized.rfind("."):
            normalized = normalized.replace(".", "").replace(",", ".")
        else:
            normalized = normalized.replace(",", "")
    elif "," in normalized and normalized.count(",") == 1:
        normalized = normalized.replace(",", ".")

    normalized = re.sub(r"[^\d.-]", "", normalized)
    if not normalized or normalized in {"-", ".", "-."}:
        return None

    try:
        return float(normalized)
    except ValueError:
        return None


def _build_cycle_link(page_url, base_url, billing_param):
    link = urljoin(page_url, base_url) if base_url else page_url
    if not billing_param or not base_url:
        return link
    separator = "&" if "?" in link else "?"
    return "%s%sbillingcycle=%s" % (link, separator, billing_param)


def _format_cycle_name(name, cycle_label):
    return "%s %s" % (name, cycle_label)


def _extract_locations(soup):
    locations = []

    for card in soup.select(".vps-location-card"):
        city = _text(card.select_one(".location-city"))
        country = _text(card.select_one(".location-country"))
        location = _join_location(city, country)
        if location and location not in locations:
            locations.append(location)

    if locations:
        return locations

    for node in soup.select(".location-flags [title]"):
        title = _normalize_spaces(node.get("title", ""))
        if title and title not in locations:
            locations.append(title)
    return locations


def _join_location(city, country):
    parts = [part.strip() for part in [city, country] if part and part.strip()]
    return ", ".join(parts)


def _summarize_locations(locations):
    if not locations:
        return ""
    if len(locations) <= 3:
        return " / ".join(locations)
    preview = ", ".join(locations[:3])
    return "%s +%d" % (preview, len(locations) - 3)


def _extract_bandwidth(soup):
    patterns = [
        r"(\d+\s*Gbps\s*-\s*\d+\s*Gbps\s*共享端口)",
        r"(\d+\s*Gbps\s*-\s*\d+\s*Gbps\s*shared\s*port)",
        r"(\d+\s*Gbps\s*[-~]\s*\d+\s*Gbps)",
    ]

    for text in _iter_bandwidth_sources(soup):
        normalized = _normalize_spaces(text)
        for pattern in patterns:
            match = re.search(pattern, normalized, re.IGNORECASE)
            if match:
                value = _normalize_spaces(match.group(1)).replace(" - ", "-")
                if "shared port" not in value.lower() and "共享端口" not in value:
                    value = "%s shared port" % value
                return value
    return ""


def _iter_bandwidth_sources(soup):
    for node in soup.select('script[type="application/ld+json"]'):
        text = _extract_bandwidth_from_json_ld(node.string or "")
        if text:
            yield text

    for node in soup.select(".faq-item, .faq-answer, .faq-column p, p"):
        text = _text(node)
        if _looks_like_bandwidth_text(text):
            yield text


def _extract_bandwidth_from_json_ld(raw_text):
    if not raw_text:
        return ""

    try:
        payload = json.loads(raw_text)
    except Exception:
        return raw_text if _looks_like_bandwidth_text(raw_text) else ""

    texts = []
    _collect_json_strings(payload, texts)
    for text in texts:
        if _looks_like_bandwidth_text(text):
            return text
    return ""


def _collect_json_strings(value, texts):
    if isinstance(value, dict):
        for item in value.values():
            _collect_json_strings(item, texts)
        return
    if isinstance(value, list):
        for item in value:
            _collect_json_strings(item, texts)
        return
    if isinstance(value, str):
        texts.append(value)


def _looks_like_bandwidth_text(text):
    lower = (text or "").lower()
    return "gbps" in lower and ("shared port" in lower or "共享端口" in text)


def _normalize_spaces(text):
    return re.sub(r"\s+", " ", text or "").strip()
