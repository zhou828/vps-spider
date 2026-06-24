# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from bs4 import BeautifulSoup


def detect_availability(products, html, rule):
    rule_type = (rule or {}).get('type', 'exists')

    if rule_type == 'selector_text':
        return _detect_with_selector_text(html, rule)

    if rule_type == 'custom_parser':
        return _detect_with_products(products)

    return _detect_with_products(products)


def _detect_with_products(products):
    items = list(products or [])
    if not items:
        return 'out_of_stock'

    has_known_status = False
    has_in_stock = False
    has_out_of_stock = False

    for product in items:
        status = str((product or {}).get('availability_status', '') or '').strip().lower()
        if not status:
            continue
        has_known_status = True
        if status == 'in_stock':
            has_in_stock = True
        elif status == 'out_of_stock':
            has_out_of_stock = True

    if has_in_stock:
        return 'in_stock'
    if has_known_status and has_out_of_stock:
        return 'out_of_stock'
    return 'in_stock'


def _detect_with_selector_text(html, rule):
    if not html:
        return 'unknown'

    selector = (rule or {}).get('selector', '').strip()
    if not selector:
        return 'unknown'

    soup = BeautifulSoup(html, 'html.parser')
    nodes = soup.select(selector)
    if not nodes:
        return 'unknown'

    text = ' '.join(node.get_text(' ', strip=True) for node in nodes).lower()
    in_stock_keywords = _split_keywords(rule.get('in_stock_keywords'))
    out_of_stock_keywords = _split_keywords(rule.get('out_of_stock_keywords'))

    if out_of_stock_keywords and any(keyword in text for keyword in out_of_stock_keywords):
        return 'out_of_stock'
    if in_stock_keywords and any(keyword in text for keyword in in_stock_keywords):
        return 'in_stock'
    return 'unknown'


def _split_keywords(raw_value):
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return [str(item).strip().lower() for item in raw_value if str(item).strip()]
    return [item.strip().lower() for item in str(raw_value).split(',') if item.strip()]
