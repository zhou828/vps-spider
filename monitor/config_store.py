# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import copy
import json


DEFAULT_MONITOR_TEMPLATE = (
    "[{trigger_reason}] {site_name}\n"
    "状态: {status}\n"
    "产品数: {product_count}\n"
    "产品: {product_name}\n"
    "价格: {price}\n"
    "位置: {location}\n"
    "链接: {link}\n"
    "扫描时间: {scanned_at}"
)


def default_monitor_settings():
    return {
        'enabled': False,
        'scheduler_poll_seconds': 30,
        'default_notify_timing': 'back_in_stock',
        'default_template': DEFAULT_MONITOR_TEMPLATE,
        'default_channels': {
            'telegram': {
                'enabled': False,
                'bot_token': '',
                'chat_id': ''
            },
            'qq': {
                'enabled': False,
                'webhook_url': ''
            },
            'wecom': {
                'enabled': False,
                'webhook_url': ''
            }
        }
    }


def default_site_monitor_settings():
    return {
        'enabled': False,
        'interval_seconds': 1800,
        'availability_rule': {
            'type': 'exists',
            'selector': '',
            'in_stock_keywords': '',
            'out_of_stock_keywords': ''
        },
        'notify_timing': '',
        'channel_override': [],
        'template_override': ''
    }


def load_json(path):
    with open(path, 'r', encoding='utf-8') as file_handle:
        return json.load(file_handle)


def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as file_handle:
        json.dump(data, file_handle, indent=2, ensure_ascii=False)


def merge_monitor_settings(config):
    merged = default_monitor_settings()
    current = config.get('monitor', {})
    merged.update({k: v for k, v in current.items() if k != 'default_channels'})
    channels = merged['default_channels']
    for channel_name, channel_defaults in channels.items():
        channel_current = current.get('default_channels', {}).get(channel_name, {})
        channel_defaults.update(channel_current)
    return merged


def merge_site_monitor_settings(site):
    merged = default_site_monitor_settings()
    current = site.get('monitor', {})
    merged.update({k: v for k, v in current.items() if k != 'availability_rule'})
    merged_rule = copy.deepcopy(merged['availability_rule'])
    merged_rule.update(current.get('availability_rule', {}))
    merged['availability_rule'] = merged_rule
    if not isinstance(merged.get('channel_override'), list):
        merged['channel_override'] = []
    return merged

