# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import copy
import logging
import threading
import time
import uuid
from datetime import datetime

from spider.fetcher import Fetcher
from spider.parser import Parser
from spider.site_parsers import get_site_crawler
from spider.site_parsers.generic import crawl_site as crawl_generic_site

from .config_store import (
    default_site_monitor_settings,
    load_json,
    merge_monitor_settings,
    merge_site_monitor_settings,
    save_json
)
from .detector import detect_availability
from .notifiers import get_notifier
from .state_store import MonitorStateStore


logger = logging.getLogger(__name__)


class MonitorManager(object):
    def __init__(self, config_loader, storage_factory, config_path='config/config.json', sites_path='config/sites.json'):
        self.config_loader = config_loader
        self.storage_factory = storage_factory
        self.config_path = config_path
        self.sites_path = sites_path
        self.state_store = MonitorStateStore()
        self.tasks = {}
        self.lock = threading.Lock()
        self.scheduler_thread = None
        self.stop_event = threading.Event()
        self.parser = Parser()
        initial_config = self.config_loader()
        self.fetcher = Fetcher(
            timeout=initial_config.get('spider', {}).get('timeout', 30),
            retry=initial_config.get('spider', {}).get('retry', 3),
            user_agent=initial_config.get('spider', {}).get('user_agent')
        )

    def start(self):
        if self.scheduler_thread and self.scheduler_thread.is_alive():
            return
        self.scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self.scheduler_thread.start()

    def _scheduler_loop(self):
        while not self.stop_event.is_set():
            try:
                settings = self.get_monitor_settings()
                if settings.get('enabled'):
                    self._run_due_sites()
                poll_seconds = self._resolve_scheduler_wait_seconds(settings)
            except Exception:
                logger.exception("Monitor scheduler loop failed")
                poll_seconds = 30
            self.stop_event.wait(poll_seconds)

    def _resolve_scheduler_wait_seconds(self, settings):
        base_poll_seconds = max(int(settings.get('scheduler_poll_seconds', 30) or 30), 5)
        due_in_seconds = []
        now = datetime.now()
        has_running_site_task = False

        for site_entry in self.list_site_monitor_settings():
            if site_entry.get('enabled') is not True:
                continue
            if self._has_running_task(site_entry['site_id']):
                has_running_site_task = True
                continue

            next_scan_at = site_entry.get('next_scan_at')
            if not next_scan_at:
                due_in_seconds.append(0)
                continue

            try:
                delta_seconds = (datetime.fromisoformat(next_scan_at) - now).total_seconds()
            except Exception:
                due_in_seconds.append(0)
                continue

            due_in_seconds.append(max(int(delta_seconds), 0))

        if not due_in_seconds:
            if has_running_site_task:
                return 1
            return base_poll_seconds

        return max(min(base_poll_seconds, min(due_in_seconds)), 1)

    def _run_due_sites(self):
        for site_entry in self.list_site_monitor_settings():
            if site_entry['enabled'] is not True:
                continue
            next_scan_at = site_entry.get('next_scan_at')
            if next_scan_at and next_scan_at > datetime.now().isoformat():
                continue
            if self._has_running_task(site_entry['site_id']):
                continue
            self.create_task(site_entry['site_id'], manual=False)

    def _has_running_task(self, site_id):
        with self.lock:
            for task in self.tasks.values():
                if task.get('site_id') == site_id and task.get('status') in ('pending', 'running'):
                    return True
        return False

    def get_monitor_settings(self):
        config = self.config_loader()
        return merge_monitor_settings(config)

    def update_monitor_settings(self, payload):
        config = self.config_loader()
        merged = merge_monitor_settings(config)
        monitor_payload = dict(payload or {})
        channels_payload = monitor_payload.pop('default_channels', {})
        merged.update(monitor_payload)
        for channel_name, channel_config in merged['default_channels'].items():
            channel_config.update(channels_payload.get(channel_name, {}))

        config['monitor'] = merged
        save_json(self.config_path, config)
        return merged

    def list_site_monitor_settings(self):
        data = load_json(self.sites_path)
        site_state = self.state_store.get_all_site_state()
        items = []
        for site in data.get('sites', []):
            monitor_settings = merge_site_monitor_settings(site)
            state = site_state.get(site.get('id'), {})
            items.append({
                'site_id': site.get('id'),
                'site_name': site.get('name'),
                'site_url': site.get('url'),
                'site_enabled': site.get('enabled', True),
                'enabled': monitor_settings.get('enabled', False),
                'interval_seconds': monitor_settings.get('interval_seconds', 1800),
                'availability_rule': monitor_settings.get('availability_rule', default_site_monitor_settings()['availability_rule']),
                'notify_timing': monitor_settings.get('notify_timing', ''),
                'channel_override': monitor_settings.get('channel_override', []),
                'template_override': monitor_settings.get('template_override', ''),
                'last_scanned_at': state.get('last_scanned_at'),
                'last_changed_at': state.get('last_changed_at'),
                'current_availability_status': state.get('current_availability_status', 'unknown'),
                'next_scan_at': self._calculate_next_scan_at(site.get('id'), monitor_settings, state)
            })
        return items

    def _calculate_next_scan_at(self, site_id, monitor_settings, state):
        last_scanned_at = state.get('last_scanned_at')
        if not last_scanned_at:
            return datetime.now().isoformat()
        try:
            last_scan_ts = datetime.fromisoformat(last_scanned_at)
            next_scan = last_scan_ts.timestamp() + max(int(monitor_settings.get('interval_seconds', 1800) or 1800), 1)
            return datetime.fromtimestamp(next_scan).isoformat()
        except Exception:
            return datetime.now().isoformat()

    def update_site_monitor_settings(self, site_id, payload):
        data = load_json(self.sites_path)
        updated = None
        for site in data.get('sites', []):
            if site.get('id') != site_id:
                continue
            current_monitor = merge_site_monitor_settings(site)
            incoming = dict(payload or {})
            current_monitor.update({k: v for k, v in incoming.items() if k != 'availability_rule'})
            merged_rule = dict(current_monitor.get('availability_rule', {}))
            merged_rule.update((incoming.get('availability_rule') or {}))
            current_monitor['availability_rule'] = merged_rule
            site['monitor'] = current_monitor
            updated = current_monitor
            break
        if updated is None:
            raise ValueError('Site not found')
        save_json(self.sites_path, data)
        return updated

    def list_scan_results(self, limit=50):
        return self.state_store.get_scan_results(limit=limit)

    def list_notifications(self, limit=50):
        return self.state_store.get_notifications(limit=limit)

    def create_task(self, site_id=None, manual=True):
        task_id = uuid.uuid4().hex
        task = {
            'task_id': task_id,
            'site_id': site_id,
            'manual': manual,
            'status': 'pending',
            'message': 'Monitor task created',
            'started_at': None,
            'finished_at': None
        }
        with self.lock:
            self.tasks[task_id] = task
        worker = threading.Thread(target=self._run_task, args=(task_id, site_id), daemon=True)
        worker.start()
        return task

    def get_task(self, task_id):
        with self.lock:
            task = self.tasks.get(task_id)
            return dict(task) if task else None

    def _update_task(self, task_id, **fields):
        with self.lock:
            if task_id in self.tasks:
                self.tasks[task_id].update(fields)

    def _run_task(self, task_id, site_id):
        self._update_task(task_id, status='running', message='Monitor scan running', started_at=datetime.now().isoformat())
        try:
            sites = self.list_site_monitor_settings()
            targets = [site for site in sites if site['site_id'] == site_id] if site_id else [
                site for site in sites if site.get('enabled') is True
            ]
            if not targets:
                raise ValueError('Monitor site not found')

            scan_count = 0
            notify_count = 0
            for site_entry in targets:
                result = self.scan_site(site_entry['site_id'])
                scan_count += 1
                notify_count += int(result.get('notification_count', 0))

            self._update_task(
                task_id,
                status='success',
                message='Monitor scan completed',
                finished_at=datetime.now().isoformat(),
                scan_count=scan_count,
                notification_count=notify_count
            )
        except Exception as error:
            logger.exception("Monitor task failed")
            self._update_task(
                task_id,
                status='failed',
                message=str(error),
                finished_at=datetime.now().isoformat()
            )

    def scan_site(self, site_id):
        site = self._get_site_config(site_id)
        site_monitor = merge_site_monitor_settings(site)
        settings = self.get_monitor_settings()

        started_at = datetime.now().isoformat()
        fetch_error = ''
        html = ''
        products = []
        availability_status = 'unknown'

        try:
            html = self.fetcher.fetch(site.get('url')) or ''
            crawler = get_site_crawler(site.get('id'))
            if crawler is crawl_generic_site:
                products = self.parser.parse(html, site) if html else []
            else:
                products = self._normalize_crawl_products(crawler(self.fetcher, self.parser, site))
            availability_status = detect_availability(products, html, site_monitor.get('availability_rule', {}))
        except Exception as error:
            logger.exception("Monitor scan failed for %s", site_id)
            fetch_error = str(error)
            availability_status = 'unknown'

        finished_at = datetime.now().isoformat()
        if not fetch_error:
            self._sync_products_snapshot(site, products, finished_at, availability_status)
        top_product = products[0] if products else {}
        scan_result = self.state_store.save_scan_result({
            'site_id': site.get('id'),
            'site_name': site.get('name'),
            'started_at': started_at,
            'finished_at': finished_at,
            'status': 'failed' if fetch_error else 'success',
            'availability_status': availability_status,
            'matched_product_count': len(products),
            'matched_products_snapshot': products[:5],
            'error_message': fetch_error
        })

        previous_state = self.state_store.get_site_state(site_id) or {}
        trigger_reason = self._resolve_trigger_reason(
            site_monitor.get('notify_timing') or settings.get('default_notify_timing', 'back_in_stock'),
            previous_state.get('current_availability_status', 'unknown'),
            availability_status
        )
        self.state_store.update_site_state(site_id, availability_status, scan_result['id'])

        notification_count = 0
        if trigger_reason:
            notification_count = self._send_notifications(
                site,
                site_monitor,
                settings,
                scan_result,
                trigger_reason,
                top_product
            )

        return {
            'scan_result': scan_result,
            'notification_count': notification_count
        }

    def _normalize_crawl_products(self, crawl_result):
        if isinstance(crawl_result, dict):
            return crawl_result.get('products') or []
        return crawl_result or []

    def _sync_products_snapshot(self, site, products, scanned_at, availability_status):
        storage = None
        try:
            config = self.config_loader()
            storage = self.storage_factory(config)
            storage.sync_monitor_result(
                site.get('id'),
                site.get('name'),
                products,
                scanned_at,
                availability_status
            )
        except Exception:
            logger.exception("Failed to sync monitor products for %s", site.get('id'))
        finally:
            if storage:
                try:
                    storage.close()
                except Exception:
                    logger.exception("Failed to close monitor sync storage")

    def _resolve_trigger_reason(self, notify_timing, previous_status, current_status):
        if current_status != 'in_stock':
            return ''
        if notify_timing == 'every_scan_if_in_stock':
            return 'every_scan_if_in_stock'
        if previous_status != 'in_stock':
            return 'back_in_stock'
        return ''

    def _send_notifications(self, site, site_monitor, settings, scan_result, trigger_reason, product):
        channels = site_monitor.get('channel_override') or []
        if not channels:
            channels = [
                channel_name for channel_name, channel_config in settings.get('default_channels', {}).items()
                if channel_config.get('enabled')
            ]

        template = site_monitor.get('template_override') or settings.get('default_template', '')
        message = self._render_message(template, site, scan_result, product, trigger_reason)
        sent_count = 0

        for channel_name in channels:
            notifier = get_notifier(channel_name)
            if notifier is None:
                continue
            channel_config = copy.deepcopy(settings.get('default_channels', {}).get(channel_name, {}))
            if not channel_config.get('enabled'):
                self.state_store.save_notification({
                    'site_id': site.get('id'),
                    'site_name': site.get('name'),
                    'scan_result_id': scan_result['id'],
                    'channel': channel_name,
                    'trigger_reason': trigger_reason,
                    'message_body': message,
                    'send_status': 'failed',
                    'sent_at': datetime.now().isoformat(),
                    'error_message': 'Channel disabled'
                })
                continue
            result = notifier.send(channel_config, message)
            success = bool(result.get('success'))
            if success:
                sent_count += 1
            self.state_store.save_notification({
                'site_id': site.get('id'),
                'site_name': site.get('name'),
                'scan_result_id': scan_result['id'],
                'channel': channel_name,
                'trigger_reason': trigger_reason,
                'message_body': message,
                'send_status': 'success' if success else 'failed',
                'sent_at': datetime.now().isoformat(),
                'error_message': result.get('error', '')
            })

        return sent_count

    def _render_message(self, template, site, scan_result, product, trigger_reason):
        safe_product = product or {}
        return template.format(
            site_name=site.get('name', ''),
            site_id=site.get('id', ''),
            status=scan_result.get('availability_status', 'unknown'),
            product_name=safe_product.get('name', '-'),
            product_count=scan_result.get('matched_product_count', 0),
            price=safe_product.get('price', '-'),
            location=safe_product.get('location', '-'),
            link=safe_product.get('link', site.get('url', '')),
            scanned_at=scan_result.get('finished_at', ''),
            trigger_reason=trigger_reason
        )

    def _get_site_config(self, site_id):
        data = load_json(self.sites_path)
        for site in data.get('sites', []):
            if site.get('id') == site_id:
                return site
        raise ValueError('Site not found')
