# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import os
import threading
from datetime import datetime


DEFAULT_STATE = {
    'scan_results': [],
    'notifications': [],
    'site_state': {}
}


class MonitorStateStore(object):
    def __init__(self, path='data/monitor_state.json'):
        self.path = path
        self.lock = threading.Lock()
        self.state = None
        self._load()

    def _load(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        if os.path.exists(self.path):
            try:
                with open(self.path, 'r', encoding='utf-8') as file_handle:
                    self.state = json.load(file_handle)
            except Exception:
                self.state = dict(DEFAULT_STATE)
        else:
            self.state = dict(DEFAULT_STATE)

        self.state.setdefault('scan_results', [])
        self.state.setdefault('notifications', [])
        self.state.setdefault('site_state', {})

    def _save(self):
        with open(self.path, 'w', encoding='utf-8') as file_handle:
            json.dump(self.state, file_handle, indent=2, ensure_ascii=False)

    def save_scan_result(self, payload):
        with self.lock:
            result = dict(payload)
            result['id'] = len(self.state['scan_results']) + 1
            self.state['scan_results'].append(result)
            self.state['scan_results'] = self.state['scan_results'][-200:]
            self._save()
            return result

    def save_notification(self, payload):
        with self.lock:
            record = dict(payload)
            record['id'] = len(self.state['notifications']) + 1
            self.state['notifications'].append(record)
            self.state['notifications'] = self.state['notifications'][-200:]
            self._save()
            return record

    def get_scan_results(self, limit=50):
        with self.lock:
            return list(reversed(self.state['scan_results'][-limit:]))

    def get_notifications(self, limit=50):
        with self.lock:
            return list(reversed(self.state['notifications'][-limit:]))

    def get_site_state(self, site_id):
        with self.lock:
            state = self.state['site_state'].get(site_id)
            return dict(state) if state else None

    def get_all_site_state(self):
        with self.lock:
            return {key: dict(value) for key, value in self.state['site_state'].items()}

    def update_site_state(self, site_id, availability_status, scan_result_id):
        with self.lock:
            current = self.state['site_state'].get(site_id, {})
            previous = current.get('current_availability_status', 'unknown')
            changed = previous != availability_status
            state = {
                'site_id': site_id,
                'previous_availability_status': previous,
                'current_availability_status': availability_status,
                'last_scan_result_id': scan_result_id,
                'last_scanned_at': datetime.now().isoformat(),
                'last_changed_at': datetime.now().isoformat() if changed else current.get('last_changed_at')
            }
            self.state['site_state'][site_id] = state
            self._save()
            return dict(state)
