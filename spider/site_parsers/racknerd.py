# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup


DEFAULT_URL = "https://www.racknerd.com/specials/"
BUY_LINK_TOKENS = (
    "cart.php",
    "cmd=cart",
    "action=add",
    "/store/",
    "whmcs",
    "checkout",
)
OUT_OF_STOCK_TOKENS = (
    "sold out",
    "out of stock",
    "unavailable",
)
IN_STOCK_TOKENS = (
    "order now",
    "buy now",
    "get started",
    "deploy now",
)
CONTAINER_SELECTORS = (
    ".pricing-table",
    ".pricing-box",
    ".pricing-item",
    ".pricing-column",
    ".package",
    ".package-box",
    ".plan",
    ".plan-box",
    ".product",
    ".product-item",
    ".special",
    ".special-item",
    ".vc_column_container",
    ".vc_col-sm-3",
    ".vc_col-sm-4",
    ".vc_col-md-3",
    ".vc_col-md-4",
    ".elementor-column",
    "article",
    "section",
    "tr",
)
PRICE_PATTERN = re.compile(r"(?P<currency>[\$\u20ac\u00a3\u00a5])\s*(?P<amount>\d+(?:[.,]\d{1,2})?)")
CPU_PATTERN = re.compile(r"\b\d+\s*(?:x\s*)?(?:vCPU|CPU|Core|Cores)\b", re.IGNORECASE)
RAM_PATTERN = re.compile(r"\b\d+(?:\.\d+)?\s*(?:MB|GB|TB)\b.*\bRAM\b", re.IGNORECASE)
DISK_PATTERN = re.compile(r"\b\d+(?:\.\d+)?\s*(?:MB|GB|TB)\b.*\b(?:NVME|SSD|HDD|STORAGE|DISK)\b", re.IGNORECASE)
BANDWIDTH_PATTERN = re.compile(
    r"(\b\d+(?:\.\d+)?\s*(?:GB|TB|PB)\b.*\b(?:TRANSFER|BANDWIDTH|TRAFFIC)\b|\bUNMETERED\b|\b\d+(?:\.\d+)?\s*GBPS\b|\b\d+(?:\.\d+)?\s*MBPS\b)",
    re.IGNORECASE
)
BILLING_PATTERNS = (
    ("triennially", re.compile(r"\b(?:triennial(?:ly)?|every\s*3\s*years?|/3\s*years?)\b", re.IGNORECASE)),
    ("biennially", re.compile(r"\b(?:biennial(?:ly)?|every\s*2\s*years?|/2\s*years?)\b", re.IGNORECASE)),
    ("annually", re.compile(r"\b(?:annually|annual|yearly|per year|/yr|/year|/annum)\b", re.IGNORECASE)),
    ("semiannually", re.compile(r"\b(?:semi-?annual(?:ly)?|every\s*6\s*months?)\b", re.IGNORECASE)),
    ("quarterly", re.compile(r"\b(?:quarterly|per quarter|/quarter)\b", re.IGNORECASE)),
    ("monthly", re.compile(r"\b(?:monthly|per month|/mo|/month)\b", re.IGNORECASE)),
)
LOCATION_LABELS = ("location", "datacenter", "dc", "region")
SPEC_LABELS = ("cpu", "ram", "memory", "disk", "storage", "bandwidth", "transfer", "location", "datacenter")


def crawl_site(fetcher, parser, site):
    del parser

    url = site.get("url") or DEFAULT_URL
    html = fetcher.fetch(url)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    products = []

    for block in _iter_plan_blocks(soup):
        product = _build_product(block, site, url)
        if product:
            products.append(product)

    return _deduplicate_products(products)


def _iter_plan_blocks(soup):
    seen = set()

    for selector in CONTAINER_SELECTORS:
        for node in soup.select(selector):
            if id(node) in seen:
                continue
            if not _looks_like_plan_block(node):
                continue
            seen.add(id(node))
            yield node

    for anchor in soup.find_all(["a", "button"]):
        if not _is_purchase_node(anchor):
            continue
        container = _find_anchor_container(anchor)
        if container is None or id(container) in seen:
            continue
        seen.add(id(container))
        yield container


def _looks_like_plan_block(node):
    if _find_purchase_node(node) is None:
        return False

    text = _normalize_spaces(_text(node))
    if not text:
        return False

    if _extract_price(text) is None:
        return False

    name = _extract_name(node)
    if name:
        return True

    return _has_spec_signal(node)


def _find_anchor_container(anchor):
    node = anchor
    for _ in range(8):
        if node is None:
            return None
        if getattr(node, "name", None) in ("div", "section", "article", "li", "tr", "td"):
            if _looks_like_plan_block(node):
                return node
        node = getattr(node, "parent", None)
    return getattr(anchor, "parent", None)


def _build_product(block, site, page_url):
    link_node = _find_purchase_node(block)
    if link_node is None:
        return None

    name = _extract_name(block)
    name = _normalize_product_name(name, page_url)
    price = _extract_price_from_block(block)
    link = _extract_link(link_node, page_url)

    if not (name and price is not None and link):
        return None

    text = _normalize_spaces(_text(block))
    specs = _extract_specs(block)

    return {
        "site_id": site.get("id"),
        "site_name": site.get("name"),
        "name": name,
        "price": price,
        "currency": _extract_currency(text),
        "billing_cycle": _extract_billing_cycle(text),
        "cpu": specs.get("cpu", ""),
        "ram": specs.get("ram", ""),
        "disk": specs.get("disk", ""),
        "bandwidth": specs.get("bandwidth", ""),
        "location": specs.get("location", ""),
        "availability_status": _extract_availability_status(block, link_node),
        "link": link,
    }


def _extract_name(node):
    table_name = _extract_name_from_table_row(node)
    if table_name:
        return table_name

    heading = node.find(["h1", "h2", "h3", "h4", "h5", "strong", "b"])
    if heading is not None:
        heading_text = _normalize_spaces(_text(heading))
        if _is_plausible_name(heading_text):
            return heading_text

    for line in _iter_text_lines(node):
        if not _is_plausible_name(line):
            continue
        return line
    return ""


def _extract_name_from_table_row(node):
    if getattr(node, "name", None) != "tr":
        return ""

    cells = node.find_all("td", recursive=False)
    if not cells:
        return ""

    for cell in cells:
        cell_text = _normalize_spaces(_text(cell))
        lower_text = cell_text.lower()
        if not cell_text:
            continue
        if PRICE_PATTERN.search(cell_text):
            continue
        if _find_purchase_node(cell) is not None:
            continue
        return cell_text

    return ""


def _is_plausible_name(text):
    if not text:
        return False
    lower_text = text.lower()
    if any(token in lower_text for token in OUT_OF_STOCK_TOKENS + IN_STOCK_TOKENS):
        return False
    if PRICE_PATTERN.search(text):
        return False
    if any(label in lower_text for label in SPEC_LABELS) and "vps" not in lower_text and "server" not in lower_text:
        return False
    return any(ch.isalpha() for ch in text)


def _normalize_product_name(name, page_url):
    normalized = _normalize_spaces(name)
    if not normalized:
        return ""

    lower_name = normalized.lower()
    lower_url = (page_url or "").lower()
    if ("kvm-vps" in lower_url or "kvm vps" in lower_url) and "vps" not in lower_name:
        if re.search(r"\b\d+(?:\.\d+)?\s*(?:mb|gb|tb)\s*ram\b", lower_name):
            return normalized.replace(" RAM", "").replace(" ram", "") + " KVM VPS"

    return normalized


def _extract_price_from_block(node):
    price_candidates = []

    for price_node in node.find_all(["span", "div", "strong", "b", "p", "td"]):
        text = _normalize_spaces(_text(price_node))
        price = _extract_price(text)
        if price is None:
            continue
        price_candidates.append((len(text), price))

    if price_candidates:
        price_candidates.sort(key=lambda item: item[0])
        return price_candidates[0][1]

    return _extract_price(_text(node))


def _extract_price(text):
    if not text:
        return None
    match = PRICE_PATTERN.search(text)
    if not match:
        return None
    amount = match.group("amount").replace(",", ".")
    try:
        return float(amount)
    except ValueError:
        return None


def _extract_currency(text):
    if not text:
        return "USD"
    match = PRICE_PATTERN.search(text)
    if not match:
        return "USD"
    return {
        "$": "USD",
        "\u20ac": "EUR",
        "\u00a3": "GBP",
        "\u00a5": "CNY",
    }.get(match.group("currency"), "USD")


def _extract_billing_cycle(text):
    normalized = _normalize_spaces(text)
    lower_text = normalized.lower()
    if "/year" in lower_text or "/yr" in lower_text or "per year" in lower_text:
        return "annually"
    if "/mo" in lower_text or "/month" in lower_text or "per month" in lower_text:
        return "monthly"
    for cycle, pattern in BILLING_PATTERNS:
        if pattern.search(normalized):
            return cycle
    return "monthly"


def _extract_specs(node):
    specs = {}
    lines = list(_iter_text_lines(node))

    for line in lines:
        lower_line = line.lower()
        if "cpu" in lower_line or "core" in lower_line or "epyc" in lower_line or "intel" in lower_line:
            specs.setdefault("cpu", _clean_spec_value(line))
        if "ram" in lower_line or "memory" in lower_line:
            specs.setdefault("ram", _clean_spec_value(line))
        if _looks_like_disk_line(lower_line):
            specs.setdefault("disk", _clean_spec_value(line))
        if "transfer" in lower_line or "bandwidth" in lower_line or "traffic" in lower_line or "gbps" in lower_line or "mbps" in lower_line or "unmetered" in lower_line:
            specs.setdefault("bandwidth", _clean_spec_value(line))
        if any(label in lower_line for label in LOCATION_LABELS):
            specs.setdefault("location", _clean_spec_value(line))

    text = _normalize_spaces(_text(node))
    if "cpu" not in specs:
        specs["cpu"] = _search_pattern(CPU_PATTERN, text)
    if "ram" not in specs:
        specs["ram"] = _search_pattern(RAM_PATTERN, text)
    if "disk" not in specs:
        specs["disk"] = _search_pattern(DISK_PATTERN, text)
    if "bandwidth" not in specs:
        specs["bandwidth"] = _search_pattern(BANDWIDTH_PATTERN, text)

    return specs


def _clean_spec_value(text):
    value = _normalize_spaces(text)
    if ":" in value:
        label, remainder = value.split(":", 1)
        if label and remainder.strip():
            return remainder.strip()
    return value


def _looks_like_disk_line(lower_line):
    if not any(token in lower_line for token in ("ssd", "nvme", "storage", "disk", "hdd")):
        return False
    if ":" in lower_line:
        return True
    return bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:mb|gb|tb)\b", lower_line))


def _search_pattern(pattern, text):
    match = pattern.search(text or "")
    if not match:
        return ""
    return _normalize_spaces(match.group(0))


def _extract_availability_status(block, node):
    text = _normalize_spaces(_text(block)).lower()
    node_text = _normalize_spaces(_text(node)).lower()
    disabled = node.has_attr("disabled") or node.get("aria-disabled") == "true"

    if disabled or any(token in text or token in node_text for token in OUT_OF_STOCK_TOKENS):
        return "out_of_stock"
    if any(token in text or token in node_text for token in IN_STOCK_TOKENS):
        return "in_stock"
    if _extract_link(node, ""):
        return "in_stock"
    return "unknown"


def _extract_link(node, page_url):
    href = (node.get("href") or node.get("data-href") or "").strip()
    if not href:
        onclick = node.get("onclick") or ""
        match = re.search(r"""['"](?P<url>[^'"]*(?:cart\.php|cmd=cart|/store/)[^'"]*)['"]""", onclick)
        if match:
            href = match.group("url")
    if not href:
        return ""
    return urljoin(page_url or DEFAULT_URL, href)


def _find_purchase_node(node):
    if _is_purchase_node(node):
        return node

    for anchor in node.find_all(["a", "button"]):
        if _is_purchase_node(anchor):
            return anchor
    return None


def _is_purchase_node(node):
    if node is None or getattr(node, "name", None) not in ("a", "button"):
        return False

    href = " ".join(
        part for part in (
            node.get("href") or "",
            node.get("data-href") or "",
            node.get("onclick") or "",
        ) if part
    ).lower()
    text = _normalize_spaces(_text(node)).lower()

    return any(token in href for token in BUY_LINK_TOKENS) or any(token in text for token in OUT_OF_STOCK_TOKENS + IN_STOCK_TOKENS)


def _has_spec_signal(node):
    text = _normalize_spaces(_text(node)).lower()
    return any(label in text for label in SPEC_LABELS)


def _iter_text_lines(node):
    seen = set()
    for child in node.find_all(["li", "p", "div", "span", "td", "th"]):
        text = _normalize_spaces(_text(child))
        if not text or text in seen:
            continue
        seen.add(text)
        yield text

    text = _normalize_spaces(_text(node))
    if text and text not in seen:
        yield text


def _text(node):
    if node is None:
        return ""
    return " ".join(node.stripped_strings)


def _normalize_spaces(text):
    return " ".join((text or "").split())


def _deduplicate_products(products):
    deduplicated = {}
    for product in products:
        key = (
            product.get("link", ""),
            product.get("name", ""),
            product.get("price", 0),
        )
        existing = deduplicated.get(key)
        if existing is None or _product_score(product) > _product_score(existing):
            deduplicated[key] = product
    return list(deduplicated.values())


def _product_score(product):
    score = 0
    for key in ("cpu", "ram", "disk", "bandwidth", "location"):
        if product.get(key):
            score += 1
    if product.get("availability_status") == "in_stock":
        score += 1
    return score
