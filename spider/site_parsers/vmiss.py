# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import re
import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


ORDER_TEXT = "order now"
STORE_PREFIX = "/store/"
PRICE_PATTERN = r"([\$\u20ac\u00a3\u00a5])\s*(\d+(?:\.\d+)?)"
SEED_PATHS = (
    "/cart.php",
    "",
)
MAX_CATEGORY_PAGES = 24
EXCLUDED_CATEGORY_SLUGS = {
    "others",
    "dedicated-server",
}
NETWORK_CODE_TOKENS = {
    "bgp",
    "cn2",
    "cmin2",
    "gia",
    "iij",
    "intl",
    "tri",
    "9929",
    "v2",
    "v3",
}
SUCCESS_DELAY_SECONDS = 1.8
RATE_LIMIT_DELAY_SECONDS = 10
RETRY_DELAY_SECONDS = 3
FETCH_ATTEMPTS = 5


def crawl_site(fetcher, parser, site):
    root_url = (site.get("url") or "https://app.vmiss.com").rstrip("/")
    category_urls = []
    seen_categories = set()
    products = []

    for seed_path in SEED_PATHS:
        seed_url = root_url + seed_path
        html = _fetch_vmiss_html(fetcher, seed_url)
        if not html:
            continue

        for category_url in _extract_category_urls(html, root_url):
            if category_url in seen_categories:
                continue
            seen_categories.add(category_url)
            category_urls.append(category_url)
            if len(category_urls) >= MAX_CATEGORY_PAGES:
                break

        if len(category_urls) >= MAX_CATEGORY_PAGES:
            break

    if not category_urls:
        return {
            "products": [],
            "snapshot_complete": True,
            "replace_locations": []
        }

    for category_url in category_urls:
        category_html = _fetch_vmiss_html(fetcher, category_url)
        if not category_html:
            continue

        category_products = _parse_category_page(category_html, site, category_url)
        products.extend(category_products)

    return {
        "products": products,
        "snapshot_complete": True,
        "replace_locations": []
    }


def _fetch_vmiss_html(fetcher, url):
    session = getattr(fetcher, "session", None)
    headers = {}
    if session is None:
        return fetcher.fetch(url)

    headers.update(getattr(session, "headers", {}))
    timeout = getattr(fetcher, "timeout", 30)
    attempts = FETCH_ATTEMPTS

    for attempt in range(attempts):
        try:
            response = session.get(url, timeout=timeout)
            if response.status_code == 429:
                wait_seconds = RATE_LIMIT_DELAY_SECONDS + attempt * 4
                time.sleep(wait_seconds)
                continue
            response.raise_for_status()
            time.sleep(SUCCESS_DELAY_SECONDS)
            return response.text
        except Exception:
            if attempt >= attempts - 1:
                return None
            time.sleep(RETRY_DELAY_SECONDS + attempt)

    return None


def _extract_category_urls(html, root_url):
    soup = BeautifulSoup(html, "html.parser")
    urls = []
    seen = set()

    for anchor in soup.find_all("a", href=True):
        href = (anchor.get("href") or "").strip()
        if not href:
            continue

        absolute_url = urljoin(root_url + "/", href)
        parsed = urlparse(absolute_url)
        path = parsed.path.rstrip("/")
        if not path.startswith(STORE_PREFIX):
            continue

        suffix = path[len(STORE_PREFIX):].strip("/")
        if not suffix or "/" in suffix:
            continue

        normalized_url = "{0}://{1}{2}".format(parsed.scheme, parsed.netloc, path)
        if normalized_url in seen:
            continue

        seen.add(normalized_url)
        urls.append(normalized_url)

    return urls


def _parse_category_page(html, site, page_url):
    soup = BeautifulSoup(html, "html.parser")
    if _should_skip_category(page_url):
        return []

    category_name = _derive_category_name(page_url)
    products = []
    seen_links = set()

    for product in _parse_package_cards(soup, site, page_url, category_name):
        link = product.get("link") or ""
        if link and link in seen_links:
            continue
        if link:
            seen_links.add(link)
        products.append(product)

    if products:
        return products

    for product in _parse_heading_sections(soup, site, page_url, category_name):
        link = product.get("link") or ""
        if link and link in seen_links:
            continue
        if link:
            seen_links.add(link)
        products.append(product)

    if products:
        return products

    for anchor in soup.find_all("a", href=True):
        link_text = _normalize_spaces(_text(anchor)).lower()
        if ORDER_TEXT not in link_text:
            continue

        href = urljoin(page_url, anchor.get("href"))
        if href in seen_links:
            continue
        seen_links.add(href)

        card = _find_product_container(anchor, href)
        if card is None:
            continue

        product = _build_product(card, site, page_url, href, category_name)
        if product:
            products.append(product)

    return products


def _parse_package_cards(soup, site, page_url, category_name):
    products = []
    for card in soup.select(".package"):
        order_anchor = card.find("a", string=lambda s: s and ORDER_TEXT in s.lower())
        if order_anchor is None:
            order_anchor = card.find("a", class_=lambda value: value and "btn-order-now" in " ".join(value if isinstance(value, list) else [value]))
        if order_anchor is None:
            continue

        href = urljoin(page_url, order_anchor.get("href") or "")
        product = _build_product(card, site, page_url, href, category_name)
        if product:
            products.append(product)
    return products


def _parse_heading_sections(soup, site, page_url, category_name):
    products = []
    headings = soup.find_all(["h3", "h4"])

    for heading in headings:
        heading_text = _normalize_spaces(_text(heading))
        if not _looks_like_product_heading(heading_text):
            continue

        section_text, order_link = _collect_heading_section(heading, page_url)
        product = _build_product_from_section(
            site,
            page_url,
            order_link,
            category_name,
            heading_text,
            section_text
        )
        if product:
            products.append(product)

    return products


def _collect_heading_section(heading, page_url):
    parts = [_normalize_spaces(_text(heading))]
    order_link = ""

    for node in heading.next_siblings:
        if getattr(node, "name", None) in ("h3", "h4"):
            break

        if getattr(node, "find_all", None):
            for anchor in node.find_all("a", href=True):
                anchor_text = _normalize_spaces(_text(anchor)).lower()
                if ORDER_TEXT in anchor_text:
                    order_link = urljoin(page_url, anchor.get("href"))
                    break
            parts.append(_normalize_spaces(_text(node)))
        else:
            parts.append(_normalize_spaces(str(node)))

        if order_link:
            # Keep collecting until next heading to preserve spec lines.
            continue

    section_text = _normalize_spaces(" ".join(part for part in parts if part))
    return section_text, order_link


def _build_product_from_section(site, page_url, product_url, category_name, heading_text, section_text):
    if not product_url:
        return None

    if _should_skip_product(product_url or page_url, category_name):
        return None

    price_info = _extract_price_info(section_text)
    name = _compose_product_name(heading_text, category_name, product_url or page_url)
    if not name or price_info["price"] <= 0:
        return None

    specs = _extract_specs_from_text(section_text)
    if not any(specs.values()):
        return None

    return {
        "site_id": site.get("id"),
        "site_name": site.get("name"),
        "name": name,
        "price": price_info["price"],
        "currency": price_info["currency"],
        "billing_cycle": price_info["billing_cycle"],
        "cpu": specs.get("cpu", ""),
        "ram": specs.get("ram", ""),
        "disk": specs.get("disk", ""),
        "bandwidth": specs.get("bandwidth", ""),
        "location": category_name,
        "availability_status": _extract_availability(section_text),
        "link": product_url or page_url
    }


def _find_product_container(anchor, href):
    current = anchor
    href_path = urlparse(href).path.rstrip("/")

    while current is not None:
        if getattr(current, "get_text", None):
            text = _normalize_spaces(current.get_text(" ", strip=True))
            if _looks_like_product_text(text):
                heading = current.find(["h2", "h3", "h4", "strong"])
                has_price = bool(re.search(PRICE_PATTERN, text))
                if heading or has_price:
                    descendants = current.find_all("a", href=True)
                    if any(
                        urlparse(urljoin(href, child.get("href"))).path.rstrip("/") == href_path
                        for child in descendants
                    ):
                        return current
        current = current.parent

    return anchor.parent


def _build_product(card, site, page_url, product_url, category_name):
    if _should_skip_product(product_url, category_name):
        return None

    text = _normalize_spaces(card.get_text(" ", strip=True))
    price_info = _extract_price_info(text)
    specs = _extract_specs(card)
    name = _compose_product_name(
        _extract_product_name(card, product_url),
        category_name,
        product_url
    )
    if not name or price_info["price"] <= 0:
        return None

    return {
        "site_id": site.get("id"),
        "site_name": site.get("name"),
        "name": name,
        "price": price_info["price"],
        "currency": price_info["currency"],
        "billing_cycle": price_info["billing_cycle"],
        "cpu": specs.get("cpu", ""),
        "ram": specs.get("ram", ""),
        "disk": specs.get("disk", ""),
        "bandwidth": specs.get("bandwidth", ""),
        "location": category_name,
        "availability_status": _extract_availability(text, card),
        "link": urljoin(page_url, product_url)
    }


def _extract_product_name(card, product_url):
    path_slug = urlparse(product_url).path.rstrip("/").split("/")[-1]
    heading = card.find(["h2", "h3", "h4", "strong"])
    if heading:
        name = _normalize_spaces(_text(heading))
        if name and ORDER_TEXT not in name.lower():
            return name

    for line in _split_text_lines(card):
        lowered = line.lower()
        if "starting from" in lowered or ORDER_TEXT in lowered:
            continue
        if re.search(PRICE_PATTERN, line):
            continue
        if re.search(r"\b(?:monthly|quarterly|annually|semiannually|available)\b", lowered):
            continue
        if re.search(r"\b(?:core|mb|gb|tb|port|bandwidth|ipv4)\b", lowered):
            continue
        return line

    return _slug_to_label(path_slug)


def _compose_product_name(plan_name, category_name, product_url):
    plan = _normalize_spaces(plan_name)
    category = _normalize_spaces(category_name)
    path_parts = [part for part in urlparse(product_url).path.rstrip("/").split("/") if part]
    slug = path_parts[-1] if path_parts else ""
    category_slug = path_parts[-2] if len(path_parts) >= 2 else ""
    fallback_plan = _slug_to_label(slug)

    if not plan:
        plan = fallback_plan

    if not category:
        return plan

    if "." in plan and any(token in plan.upper() for token in ("BASIC", "CORE", "PRO", "ELITE", "ULTRA")):
        return plan

    plan_upper = plan.upper()
    generic_tiers = {
        "BASIC",
        "CORE",
        "PRO",
        "ELITE",
        "ULTRA",
        "STARTER",
        "ADVANCED",
        "PREMIUM"
    }

    if plan_upper in generic_tiers:
        slug_label = _slug_to_dotted_label(category_slug, plan)
        if slug_label:
            return slug_label
        return "{0} {1}".format(category, _format_plan_suffix(plan))

    if category.lower() in plan.lower():
        return plan

    return "{0} {1}".format(category, plan)


def _derive_category_name(page_url):
    slug = urlparse(page_url).path.rstrip("/").split("/")[-1]
    return _slug_to_location_label(slug)


def _should_skip_category(page_url):
    parts = [part for part in urlparse(page_url).path.strip("/").split("/") if part]
    if len(parts) < 2:
        return False
    return parts[1].lower() in EXCLUDED_CATEGORY_SLUGS


def _should_skip_product(product_url, category_name):
    if _should_skip_category(product_url):
        return True

    category = (category_name or "").lower()
    if "dedicated" in category or category == "others":
        return True

    return False


def _slug_to_label(slug):
    text = (slug or "").strip().strip("/")
    if not text:
        return ""

    text = text.replace("-", " ").replace(".", " ")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""

    parts = []
    for token in text.split(" "):
        if token.isupper() or token.isdigit():
            parts.append(token)
        elif len(token) <= 4:
            parts.append(token.upper())
        else:
            parts.append(token[:1].upper() + token[1:])
    return " ".join(parts)


def _slug_to_location_label(slug):
    text = (slug or "").strip().strip("/")
    if not text:
        return ""

    tokens = [token for token in text.replace(".", "-").split("-") if token]
    if not tokens:
        return ""

    return ".".join(_compact_category_tokens(tokens))


def _slug_to_dotted_label(category_slug, plan_name):
    category_text = (category_slug or "").strip().strip("/")
    plan_text = _format_plan_suffix(plan_name)
    if not category_text:
        return plan_text

    category_tokens = [token for token in category_text.replace(".", "-").split("-") if token]
    if not category_tokens:
        return plan_text

    prefix_parts = _compact_category_tokens(category_tokens)
    prefix = ".".join(prefix_parts)
    return "{0}.{1}".format(prefix, plan_text) if plan_text else prefix


def _format_plan_suffix(plan_name):
    text = _normalize_spaces(plan_name)
    if not text:
        return ""
    if text.isupper():
        return text[:1] + text[1:].lower()
    return text[:1].upper() + text[1:]


def _compact_category_tokens(tokens):
    if not tokens:
        return []

    normalized = [token.strip().lower() for token in tokens if token.strip()]
    if not normalized:
        return []

    if len(normalized) == 1:
        return [normalized[0].upper()]

    first_code_index = None
    for index, token in enumerate(normalized[1:], start=1):
        if token in NETWORK_CODE_TOKENS or any(char.isdigit() for char in token):
            first_code_index = index
            break

    if first_code_index is None:
        city_tokens = normalized[1:]
        suffix_tokens = []
    else:
        city_tokens = normalized[1:first_code_index]
        suffix_tokens = normalized[first_code_index:]

    parts = [normalized[0].upper()]
    compact_city = _compact_city_tokens(city_tokens)
    if compact_city:
        parts.append(compact_city)
    parts.extend(token.upper() for token in suffix_tokens)
    return parts


def _compact_city_tokens(tokens):
    cleaned = [token for token in tokens if token]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0].upper()
    return "".join(token[:1].upper() for token in cleaned)


def _split_text_lines(card):
    lines = []
    raw_lines = card.get_text("\n", strip=True).splitlines()
    for line in raw_lines:
        cleaned = _normalize_spaces(line)
        if cleaned:
            lines.append(cleaned)
    return lines


def _extract_price_info(text):
    price = 0.0
    currency = "USD"
    billing_cycle = ""

    match = re.search(PRICE_PATTERN, text)
    if match:
        currency = _detect_currency(text, match.group(1))
        price = float(match.group(2))

    lowered = text.lower()
    if "monthly" in lowered:
        billing_cycle = "monthly"
    elif "quarterly" in lowered:
        billing_cycle = "quarterly"
    elif "semiannually" in lowered or "semi-annually" in lowered:
        billing_cycle = "semiannually"
    elif "annually" in lowered or "yearly" in lowered:
        billing_cycle = "annually"

    return {
        "price": price,
        "currency": currency,
        "billing_cycle": billing_cycle
    }


def _extract_specs(card):
    specs = {
        "cpu": "",
        "ram": "",
        "disk": "",
        "bandwidth": "",
    }

    text_lines = _split_text_lines(card)
    joined_text = _normalize_spaces(card.get_text(" ", strip=True))

    # First pass: try to infer from structured label/value patterns in the card.
    for node in card.find_all(["li", "div", "span", "p", "td"]):
        line = _normalize_spaces(_text(node))
        if not line or len(line) > 120:
            continue
        lowered = line.lower()

        if not specs["cpu"] and ("vcpu" in lowered or " cpu" in " " + lowered or "core" in lowered):
            value = _extract_cpu_from_line(line)
            if value:
                specs["cpu"] = value

        if not specs["ram"] and ("ram" in lowered or "memory" in lowered):
            value = _extract_ram_from_line(line)
            if value:
                specs["ram"] = value

        if not specs["disk"] and any(token in lowered for token in ("disk", "storage", "ssd", "nvme", "hdd")):
            value = _extract_disk_from_line(line)
            if value:
                specs["disk"] = value

        if not specs["bandwidth"] and any(token in lowered for token in ("bandwidth", "traffic", "port", "transfer", "mbps", "gbps")):
            value = _extract_bandwidth_from_line(line)
            if value:
                specs["bandwidth"] = value

    # Second pass: fall back to all text lines in the matched card.
    for line in text_lines:
        if not specs["cpu"]:
            specs["cpu"] = _extract_cpu_from_line(line)
        if not specs["ram"]:
            specs["ram"] = _extract_ram_from_line(line)
        if not specs["disk"]:
            specs["disk"] = _extract_disk_from_line(line)
        if not specs["bandwidth"]:
            specs["bandwidth"] = _extract_bandwidth_from_line(line)

    # Final pass: use the full card text for patterns that may span multiple nodes.
    if not specs["cpu"]:
        specs["cpu"] = _extract_cpu_from_line(joined_text)
    if not specs["ram"]:
        specs["ram"] = _extract_ram_from_line(joined_text)
    if not specs["disk"]:
        specs["disk"] = _extract_disk_from_line(joined_text)
    if not specs["bandwidth"]:
        specs["bandwidth"] = _extract_bandwidth_from_line(joined_text)

    return specs


def _extract_specs_from_text(text):
    normalized = _normalize_spaces(text)
    return {
        "cpu": _extract_cpu_from_line(normalized),
        "ram": _extract_ram_from_line(normalized),
        "disk": _extract_disk_from_line(normalized),
        "bandwidth": _extract_bandwidth_from_line(normalized),
    }


def _map_currency_symbol(symbol):
    return {
        "$": "USD",
        "\u20ac": "EUR",
        "\u00a3": "GBP",
        "\u00a5": "JPY"
    }.get(symbol, "USD")


def _detect_currency(text, symbol):
    lowered = (text or "").lower()
    if "cad" in lowered:
        return "CAD"
    if "usd" in lowered:
        return "USD"
    if "eur" in lowered:
        return "EUR"
    if "gbp" in lowered:
        return "GBP"
    return _map_currency_symbol(symbol)


def _extract_spec(text, pattern):
    match = re.search(pattern, text, re.IGNORECASE)
    return _normalize_spaces(match.group(1)) if match else ""


def _extract_cpu_from_line(text):
    patterns = (
        r"(\d+(?:\.\d+)?)\s*(?:v)?cpu\b",
        r"(\d+(?:\.\d+)?)\s*core(?:s)?\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            count = match.group(1)
            if "vcpu" in pattern.lower():
                return "{0} vCPU".format(count)
            return "{0} Core".format(count)
    return ""


def _extract_ram_from_line(text):
    patterns = (
        r"(\d+(?:\.\d+)?)\s*(MB|GB|TB)\s*(?:RAM|Memory)\b",
        r"\b(?:RAM|Memory)\b[:\s-]*(\d+(?:\.\d+)?)\s*(MB|GB|TB)",
        r"(\d+(?:\.\d+)?)\s*(MB|GB|TB)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        value = match.group(1)
        unit = match.group(2).upper()
        return "{0} {1}".format(value, unit)
    return ""


def _extract_disk_from_line(text):
    patterns = (
        r"(\d+(?:\.\d+)?)\s*(MB|GB|TB)\s*(SSD|NVME|HDD)\b",
        r"\b(?:Disk|Storage)\b[:\s-]*(\d+(?:\.\d+)?)\s*(MB|GB|TB)\s*(SSD|NVME|HDD)?",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        value = match.group(1)
        unit = match.group(2).upper()
        media = (match.group(3) or "").upper()
        return "{0} {1}{2}".format(value, unit, (" " + media) if media else "")
    return ""


def _extract_bandwidth_from_line(text):
    port_match = re.search(r"(\d+(?:\.\d+)?)\s*(Mbps|Gbps)\s*Port", text, re.IGNORECASE)
    traffic_match = re.search(r"(\d+(?:\.\d+)?)\s*(MB|GB|TB)\s*(?:Bandwidth|Traffic|Transfer)", text, re.IGNORECASE)
    parts = []
    if port_match:
        parts.append("{0} {1} Port".format(port_match.group(1), _format_rate_unit(port_match.group(2))))
    if traffic_match:
        parts.append("{0} {1} Bandwidth".format(traffic_match.group(1), _format_size_unit(traffic_match.group(2))))
    if not parts:
        generic_speed = re.search(r"(\d+(?:\.\d+)?)\s*(Mbps|Gbps)\b", text, re.IGNORECASE)
        if generic_speed:
            parts.append("{0} {1}".format(generic_speed.group(1), _format_rate_unit(generic_speed.group(2))))
    return ", ".join(parts)


def _format_rate_unit(unit):
    normalized = (unit or "").lower()
    if normalized == "mbps":
        return "Mbps"
    if normalized == "gbps":
        return "Gbps"
    return unit


def _format_size_unit(unit):
    normalized = (unit or "").lower()
    if normalized == "mb":
        return "MB"
    if normalized == "gb":
        return "GB"
    if normalized == "tb":
        return "TB"
    return unit


def _extract_availability(text, card=None):
    lowered = text.lower()
    if "out of stock" in lowered:
        return "out_of_stock"

    if card is not None:
        order_anchor = card.find(
            "a",
            class_=lambda value: value and "btn-order-now" in " ".join(
                value if isinstance(value, list) else [value]
            )
        )
        if order_anchor is not None:
            classes = order_anchor.get("class") or []
            if isinstance(classes, str):
                classes = [classes]
            normalized_classes = {item.strip().lower() for item in classes if item}
            if "disabled" in normalized_classes:
                return "out_of_stock"
            return "in_stock"

    available_match = re.search(r"(\d+)\s+Available", text, re.IGNORECASE)
    if available_match:
        return "in_stock" if int(available_match.group(1)) > 0 else "out_of_stock"

    if ORDER_TEXT in lowered:
        return "in_stock"

    return "unknown"


def _looks_like_product_heading(text):
    normalized = _normalize_spaces(text)
    if not normalized:
        return False

    upper = normalized.upper()
    generic_tiers = (
        "BASIC",
        "CORE",
        "PRO",
        "ELITE",
        "ULTRA",
    )
    if upper in generic_tiers:
        return True

    return "." in normalized and any(token in upper for token in generic_tiers)


def _looks_like_product_text(text):
    lowered = text.lower()
    return ORDER_TEXT in lowered or "starting from" in lowered


def _text(node):
    if node is None:
        return ""
    return " ".join(node.stripped_strings)


def _normalize_spaces(text):
    return re.sub(r"\s+", " ", text or "").strip()
