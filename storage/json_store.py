# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import os
import logging
from datetime import datetime, timedelta
from .base import StorageBase

logger = logging.getLogger(__name__)


class JSONStorage(StorageBase):
    def __init__(self, file_path='data/vps.json'):
        self.file_path = file_path
        self.data = {'vps_products': [], 'price_history': [], 'sites': []}
        self.init()

    def init(self):
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)

        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    self.data = json.load(f)
            except Exception as e:
                logger.error("Load JSON file failed: {0}".format(e))
                self.data = {'vps_products': [], 'price_history': [], 'sites': []}

        logger.info("JSON storage initialized: {0}".format(self.file_path))

    def _save(self):
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    def save_vps(self, vps_data):
        vps_data['id'] = len(self.data['vps_products']) + 1
        vps_data['created_at'] = vps_data.get('created_at', datetime.now().isoformat())
        vps_data['availability_status'] = vps_data.get('availability_status', 'unknown')

        self.data['vps_products'].append(vps_data)

        history_entry = {
            'site_id': vps_data.get('site_id'),
            'site_name': vps_data.get('site_name'),
            'name': vps_data.get('name'),
            'price': vps_data.get('price', 0),
            'currency': vps_data.get('currency', 'USD'),
            'recorded_at': vps_data.get('created_at')
        }

        if 'billing_cycle' not in vps_data:
            vps_data['billing_cycle'] = ''

        self.data['price_history'].append(history_entry)

        self._save()
        return vps_data['id']

    def get_vps_list(self, filters=None, page=1, page_size=20, sort_by='price', sort_order='asc'):
        items = self.data['vps_products'].copy()

        if filters:
            if filters.get('site_id'):
                items = [v for v in items if v.get('site_id') == filters['site_id']]

            if filters.get('site_name'):
                items = [v for v in items if filters['site_name'].lower() in v.get('site_name', '').lower()]

            if filters.get('name'):
                items = [v for v in items if filters['name'].lower() in v.get('name', '').lower()]

            if filters.get('min_price') is not None:
                items = [v for v in items if v.get('price', 0) >= filters['min_price']]

            if filters.get('max_price') is not None:
                items = [v for v in items if v.get('price', 0) <= filters['max_price']]

            if filters.get('cpu'):
                items = [v for v in items if filters['cpu'].lower() in v.get('cpu', '').lower()]

            if filters.get('ram'):
                items = [v for v in items if filters['ram'].lower() in v.get('ram', '').lower()]

            if filters.get('availability_status'):
                items = [v for v in items if v.get('availability_status', 'unknown') == filters['availability_status']]

        sort_mapping = {
            'price': lambda item: float(item.get('price', 0) or 0),
            'site_name': lambda item: str(item.get('site_name', '') or '').lower(),
            'name': lambda item: str(item.get('name', '') or '').lower(),
            'location': lambda item: str(item.get('location', '') or '').lower(),
            'created_at': lambda item: str(item.get('created_at', '') or '')
        }
        sort_key = sort_mapping.get(sort_by, sort_mapping['price'])
        reverse = str(sort_order).lower() == 'desc'
        items.sort(
            key=lambda item: (sort_key(item), str(item.get('created_at', '') or '')),
            reverse=reverse
        )

        total = len(items)

        offset = (page - 1) * page_size
        items = items[offset:offset + page_size]

        return {
            'items': items,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }

    def get_vps_by_id(self, vps_id):
        for vps in self.data['vps_products']:
            if vps.get('id') == vps_id:
                return vps
        return None

    def get_sites(self):
        site_map = {}
        for vps in self.data['vps_products']:
            site_id = vps.get('site_id')
            site_name = vps.get('site_name')
            if site_id and site_id not in site_map:
                site_map[site_id] = {'site_id': site_id, 'site_name': site_name}
        return list(site_map.values())

    def get_site_product_counts(self):
        counts = {}
        for vps in self.data['vps_products']:
            site_id = vps.get('site_id')
            if not site_id:
                continue
            counts[site_id] = counts.get(site_id, 0) + 1
        return counts

    def get_price_history(self, site_id=None, days=30):
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()

        history = [h for h in self.data['price_history'] if h.get('recorded_at', '') >= cutoff]

        if site_id:
            history = [h for h in history if h.get('site_id') == site_id]

        return sorted(history, key=lambda x: x.get('recorded_at', ''))

    def sync_monitor_result(self, site_id, site_name, products, scanned_at, availability_status):
        changed = False

        if products:
            self.data['vps_products'] = [v for v in self.data['vps_products'] if v.get('site_id') != site_id]
            next_id = max([int(v.get('id', 0) or 0) for v in self.data['vps_products']] or [0]) + 1

            for product in products:
                normalized = dict(product)
                normalized['id'] = next_id
                next_id += 1
                normalized['site_id'] = site_id
                normalized['site_name'] = site_name
                normalized['created_at'] = scanned_at
                normalized['availability_status'] = normalized.get('availability_status') or availability_status or 'unknown'
                normalized.setdefault('billing_cycle', '')
                self.data['vps_products'].append(normalized)

                recorded_day = str(scanned_at or '')[:10]
                history_match = None
                for entry in self.data['price_history']:
                    if (
                        entry.get('site_id') == site_id and
                        entry.get('name') == normalized.get('name') and
                        str(entry.get('recorded_at', ''))[:10] == recorded_day
                    ):
                        history_match = entry
                        break

                if history_match:
                    history_match['site_name'] = site_name
                    history_match['price'] = normalized.get('price', 0)
                    history_match['currency'] = normalized.get('currency', 'USD')
                    history_match['recorded_at'] = scanned_at
                else:
                    self.data['price_history'].append({
                        'site_id': site_id,
                        'site_name': site_name,
                        'name': normalized.get('name'),
                        'price': normalized.get('price', 0),
                        'currency': normalized.get('currency', 'USD'),
                        'recorded_at': scanned_at
                    })
            changed = True
        elif availability_status == 'out_of_stock':
            for product in self.data['vps_products']:
                if product.get('site_id') != site_id:
                    continue
                product['availability_status'] = 'out_of_stock'
                product['created_at'] = scanned_at
                changed = True

        if changed:
            self._save()

    def delete_site_snapshot(self, site_id):
        original_count = len(self.data['vps_products'])
        self.data['vps_products'] = [v for v in self.data['vps_products'] if v.get('site_id') != site_id]
        removed = original_count - len(self.data['vps_products'])
        if removed:
            self._save()
        return removed

    def delete_site_locations(self, site_id, locations):
        location_set = {location for location in (locations or []) if location}
        if not location_set:
            return 0

        original_count = len(self.data['vps_products'])
        self.data['vps_products'] = [
            v for v in self.data['vps_products']
            if not (v.get('site_id') == site_id and v.get('location') in location_set)
        ]
        removed = original_count - len(self.data['vps_products'])
        if removed:
            self._save()
        return removed

    def delete_site_products(self, site_id):
        original_count = len(self.data['vps_products'])
        self.data['vps_products'] = [v for v in self.data['vps_products'] if v.get('site_id') != site_id]
        self.data['price_history'] = [h for h in self.data['price_history'] if h.get('site_id') != site_id]
        removed = original_count - len(self.data['vps_products'])
        if removed:
            self._save()
        return removed

    def delete_vps(self, vps_id):
        target = None
        for vps in self.data['vps_products']:
            if vps.get('id') == vps_id:
                target = vps
                break

        if not target:
            return False

        original_count = len(self.data['vps_products'])
        self.data['vps_products'] = [v for v in self.data['vps_products'] if v.get('id') != vps_id]
        self.data['price_history'] = [
            h for h in self.data['price_history']
            if not (
                h.get('site_id') == target.get('site_id') and
                h.get('name') == target.get('name') and
                h.get('price') == target.get('price') and
                h.get('recorded_at') == target.get('created_at')
            )
        ]

        if len(self.data['vps_products']) < original_count:
            self._save()
            return True
        return False

    def close(self):
        self._save()
