# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
from urllib.parse import urljoin

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - optional dependency fallback
    BeautifulSoup = None


def crawl_site(fetcher, parser, site):
    api_base = 'https://api.vmrack.net'
    pricing_url = site.get('url') or 'https://www.vmrack.net/pricing'
    page_html = fetcher.fetch(pricing_url) or ''
    payload = {
        'offset': 0,
        'limit': 0,
        'status': 1,
        'sort': 'priority',
        'order': 'asc',
        'from_page': 2
    }

    bandwidth_response = fetcher.fetch_json(
        '{0}/v1/bandwidth_type/list'.format(api_base)
    ) or {}
    product_response = fetcher.fetch_json(
        '{0}/v1/product/set/compute/search/no_user'.format(api_base),
        method='POST',
        payload=payload,
        headers={
            'Origin': 'https://www.vmrack.net',
            'Referer': pricing_url
        }
    ) or {}

    bandwidth_map = _build_bandwidth_map(
        bandwidth_response.get('data', {}).get('list', [])
    )
    page_status_map = _build_page_status_map(page_html)
    products = product_response.get('data', {}).get('list', [])

    normalized = []
    for item in products:
        product = _normalize_product(item, site, bandwidth_map, pricing_url, page_status_map)
        if product:
            normalized.append(product)

    return normalized


def _build_bandwidth_map(items):
    mapping = {}
    for item in items:
        item_id = item.get('id')
        if not item_id:
            continue
        name = _parse_localized_value(item.get('name'))
        desc = _parse_localized_value(item.get('desc'))
        label = name
        if desc:
            label = '{0} ({1})'.format(name, desc) if name else desc
        mapping[item_id] = label
    return mapping


def _normalize_product(item, site, bandwidth_map, fallback_link, page_status_map=None):
    name = item.get('name', '').strip()
    if not name:
        return None
    availability_status = (page_status_map or {}).get(name) or _get_availability_status(item)

    price = _parse_price(item.get('price'))
    location = _parse_localized_value(item.get('region_name'))
    bandwidth_type = bandwidth_map.get(item.get('bandwidth_type_id'), '')
    bandwidth_value = (item.get('bandwidth') or '').strip()
    traffic = _format_traffic(item.get('traffic'))
    bandwidth = ''
    if traffic:
        bandwidth = traffic
    if bandwidth_value:
        speed = '{0} Mbps'.format(bandwidth_value)
        bandwidth = '{0}, {1}'.format(bandwidth, speed) if bandwidth else speed
    if bandwidth_type:
        bandwidth = '{0} {1}'.format(bandwidth, bandwidth_type).strip()

    disk = (item.get('sys_disk_capacity') or '').strip()
    if disk:
        disk = '{0} GB SSD'.format(disk)

    link = (item.get('order_url') or '').strip() or fallback_link
    link = urljoin('https://www.vmrack.net', link)

    return {
        'site_id': site.get('id'),
        'site_name': site.get('name'),
        'name': name,
        'price': price,
        'currency': 'USD',
        'billing_cycle': 'monthly',
        'cpu': _format_unit(item.get('cpu'), 'vCPU'),
        'ram': _format_unit(item.get('mem'), 'GB'),
        'disk': disk,
        'bandwidth': bandwidth,
        'location': location,
        'availability_status': availability_status,
        'link': link
    }


def _build_page_status_map(html):
    if not html or BeautifulSoup is None:
        return {}

    soup = BeautifulSoup(html, 'html.parser')
    status_map = {}

    for button in soup.find_all('button'):
        button_text = ' '.join(button.stripped_strings).strip().lower()
        if button_text not in ('sold out', 'buy now'):
            continue

        product_name = _find_product_name_for_button(button)
        if not product_name:
            continue

        status_map[product_name] = 'out_of_stock' if button_text == 'sold out' else 'in_stock'

    return status_map


def _find_product_name_for_button(button):
    node = button
    while node is not None:
        if getattr(node, 'find', None):
            title = node.find(
                ['span', 'h1', 'h2', 'h3', 'h4'],
                string=lambda value: isinstance(value, str) and 'VPS' in value
            )
            if title:
                return title.get_text(strip=True)
        node = node.parent
    return ''


def _get_availability_status(item):
    quantity = _to_number(item.get('num'))
    if quantity is not None:
        return 'in_stock' if quantity > 0 else 'out_of_stock'

    stock_status = _to_number(item.get('stock_status'))
    if stock_status is not None:
        if stock_status == 3:
            return 'out_of_stock'
        return 'in_stock'

    false_like_flags = (
        'can_order',
        'orderable',
        'available',
        'in_stock',
        'has_stock',
        'on_sale',
        'enabled'
    )
    for key in false_like_flags:
        value = item.get(key)
        if isinstance(value, bool) and value is False:
            return 'out_of_stock'
        if isinstance(value, int) and key in ('available', 'in_stock', 'has_stock') and value <= 0:
            return 'out_of_stock'

    blocked_status_keys = (
        'stock_status',
        'status_text',
        'sale_status',
        'button_text',
        'order_text',
        'tips',
        'remark'
    )
    blocked_tokens = (
        'sold out',
        'out of stock',
        'unavailable',
        'unavailable now',
        'not available',
        'disabled',
        '售罄',
        '无货',
        '缺货',
        '不可用',
        '不可购买',
        '已售完'
    )
    for key in blocked_status_keys:
        value = _parse_localized_value(item.get(key)).lower()
        if value and any(token in value for token in blocked_tokens):
            return 'out_of_stock'

    return 'in_stock'


def _to_number(value):
    try:
        if value in (None, ''):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_localized_value(value):
    if not value:
        return ''

    if isinstance(value, dict):
        return value.get('en') or value.get('zh-CN') or ''

    if isinstance(value, str):
        value = value.strip()
        if not value:
            return ''
        if value.startswith('{') and value.endswith('}'):
            try:
                data = json.loads(value)
                if isinstance(data, dict):
                    return data.get('en') or data.get('zh-CN') or ''
            except (TypeError, ValueError):
                return value
        return value

    return str(value)


def _parse_price(value):
    try:
        return round(float(value) / 10000.0, 2)
    except (TypeError, ValueError):
        return 0.0


def _format_unit(value, unit):
    value = (value or '').strip()
    if not value:
        return ''
    return '{0} {1}'.format(value, unit)


def _format_traffic(traffic):
    if not isinstance(traffic, dict):
        return ''

    amount = traffic.get('traffic')
    unit = traffic.get('unit')

    if amount in (None, ''):
        return ''
    if amount == -1:
        return 'Unlimited Traffic'

    try:
        amount_value = float(amount)
    except (TypeError, ValueError):
        return ''

    if unit == 1:
        return '{0:.0f} GB/mo'.format(amount_value)
    if unit == 2:
        return '{0:.0f} TB/mo'.format(amount_value)
    return '{0:g} /mo'.format(amount_value)
