# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import logging
import threading
import uuid
from datetime import datetime

from flask import Flask, jsonify, request
from flask_cors import CORS

from monitor.manager import MonitorManager
from spider.runner import SpiderRunner


logger = logging.getLogger(__name__)


def load_sites_config():
    with open('config/sites.json', 'r', encoding='utf-8') as f:
        return json.load(f)


def save_sites_config(data):
    with open('config/sites.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def sort_sites_enabled_first(sites):
    enabled_sites = []
    disabled_sites = []
    for site in sites or []:
        if site.get('enabled', True):
            enabled_sites.append(site)
        else:
            disabled_sites.append(site)
    return enabled_sites + disabled_sites


def normalize_sites_config(data):
    payload = dict(data or {})
    payload['sites'] = sort_sites_enabled_first(payload.get('sites', []))
    return payload


class CrawlTaskManager:
    def __init__(self, storage_factory, config_loader):
        self.storage_factory = storage_factory
        self.config_loader = config_loader
        self.tasks = {}
        self.lock = threading.Lock()

    def create_task(self, site_id=None):
        task_id = uuid.uuid4().hex
        task = {
            'task_id': task_id,
            'site_id': site_id,
            'status': 'pending',
            'message': 'Task created',
            'product_count': 0,
            'started_at': None,
            'finished_at': None
        }

        with self.lock:
            self.tasks[task_id] = task

        worker = threading.Thread(
            target=self._run_task,
            args=(task_id, site_id),
            daemon=True
        )
        worker.start()
        return task

    def get_task(self, task_id):
        with self.lock:
            task = self.tasks.get(task_id)
            return dict(task) if task else None

    def _update_task(self, task_id, **fields):
        with self.lock:
            if task_id not in self.tasks:
                return
            self.tasks[task_id].update(fields)

    def _run_task(self, task_id, site_id=None):
        self._update_task(
            task_id,
            status='running',
            message='Crawl in progress',
            started_at=datetime.now().isoformat()
        )

        storage = None
        try:
            config = self.config_loader()
            storage = self.storage_factory(config)
            runner = SpiderRunner(config, storage)
            results = runner.run(site_id)
            message = 'Crawl completed'
            if site_id:
                message = 'Site crawl completed'

            self._update_task(
                task_id,
                status='success',
                message=message,
                product_count=len(results),
                finished_at=datetime.now().isoformat()
            )
        except Exception as error:
            logger.exception("Crawl task failed")
            self._update_task(
                task_id,
                status='failed',
                message=str(error),
                finished_at=datetime.now().isoformat()
            )
        finally:
            if storage:
                try:
                    storage.close()
                except Exception:
                    logger.exception("Failed to close task storage")


def create_app(storage, config_loader=None, storage_factory=None):
    app = Flask(__name__, static_folder='static')
    CORS(app)

    if config_loader is None:
        def config_loader():
            with open('config/config.json', 'r', encoding='utf-8') as f:
                return json.load(f)

    if storage_factory is None:
        from storage.factory import create_storage as storage_factory

    task_manager = CrawlTaskManager(storage_factory, config_loader)
    monitor_manager = MonitorManager(config_loader, storage_factory)
    monitor_manager.start()

    @app.route('/')
    def index():
        return app.send_static_file('index.html')

    @app.route('/api/vps')
    def get_vps_list():
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        sort_by = request.args.get('sort_by', 'price', type=str)
        sort_order = request.args.get('sort_order', 'asc', type=str)

        filters = {}
        if request.args.get('site_id'):
            filters['site_id'] = request.args.get('site_id')
        if request.args.get('site_name'):
            filters['site_name'] = request.args.get('site_name')
        if request.args.get('name'):
            filters['name'] = request.args.get('name')
        if request.args.get('min_price'):
            filters['min_price'] = float(request.args.get('min_price'))
        if request.args.get('max_price'):
            filters['max_price'] = float(request.args.get('max_price'))
        if request.args.get('cpu'):
            filters['cpu'] = request.args.get('cpu')
        if request.args.get('ram'):
            filters['ram'] = request.args.get('ram')
        if request.args.get('availability_status'):
            filters['availability_status'] = request.args.get('availability_status')

        return jsonify(storage.get_vps_list(filters, page, page_size, sort_by, sort_order))

    @app.route('/api/vps/<int:vps_id>')
    def get_vps(vps_id):
        vps = storage.get_vps_by_id(vps_id)
        if vps:
            return jsonify(vps)
        return jsonify({'error': 'Not found'}), 404

    @app.route('/api/vps/<int:vps_id>', methods=['DELETE'])
    def delete_vps(vps_id):
        try:
            deleted = storage.delete_vps(vps_id)
            if not deleted:
                return jsonify({'error': 'Product not found'}), 404
            return jsonify({'success': True, 'vps_id': vps_id})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites')
    def get_sites():
        try:
            data = load_sites_config()
            sites = [
                {
                    'site_id': site.get('id'),
                    'site_name': site.get('name'),
                    'enabled': site.get('enabled', True)
                }
                for site in data.get('sites', [])
                if site.get('enabled', True)
            ]
            return jsonify(sites)
        except Exception as error:
            logger.warning("Load configured sites failed: %s", error)
            return jsonify(storage.get_sites())

    @app.route('/api/price-history')
    def get_price_history():
        site_id = request.args.get('site_id')
        days = request.args.get('days', 30, type=int)
        history = storage.get_price_history(site_id, days)
        return jsonify(history)

    @app.route('/api/sites/config', methods=['GET'])
    def get_site_configs():
        try:
            data = load_sites_config()
            product_counts = storage.get_site_product_counts()
            sites = []
            for site in data.get('sites', []):
                site_copy = dict(site)
                site_copy['product_count'] = int(product_counts.get(site.get('id'), 0))
                sites.append(site_copy)
            return jsonify(sites)
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites/config', methods=['POST'])
    def add_site_config():
        try:
            site_data = request.json
            data = load_sites_config()

            for site in data.get('sites', []):
                if site['id'] == site_data.get('id'):
                    return jsonify({'error': 'Site ID already exists'}), 400

            data['sites'].append(site_data)
            data = normalize_sites_config(data)
            save_sites_config(data)
            return jsonify({'success': True})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites/config/<site_id>', methods=['PUT'])
    def update_site_config(site_id):
        try:
            site_data = request.json
            data = load_sites_config()

            updated = False
            for index, site in enumerate(data.get('sites', [])):
                if site['id'] == site_id:
                    data['sites'][index].update(site_data)
                    updated = True
                    break

            if not updated:
                return jsonify({'error': 'Site not found'}), 404

            data = normalize_sites_config(data)
            save_sites_config(data)
            return jsonify({'success': True})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites/config/<site_id>', methods=['DELETE'])
    def delete_site_config(site_id):
        try:
            data = load_sites_config()
            original_count = len(data.get('sites', []))
            data['sites'] = [site for site in data.get('sites', []) if site['id'] != site_id]

            if len(data['sites']) == original_count:
                return jsonify({'error': 'Site not found'}), 404

            save_sites_config(data)
            return jsonify({'success': True})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites/config/reorder', methods=['POST'])
    def reorder_site_configs():
        try:
            payload = request.json or {}
            site_ids = payload.get('site_ids')
            if not isinstance(site_ids, list) or not site_ids:
                return jsonify({'error': 'site_ids is required'}), 400

            data = load_sites_config()
            sites = data.get('sites', [])
            order_map = {}
            for index, site_id in enumerate(site_ids):
                if isinstance(site_id, str) and site_id not in order_map:
                    order_map[site_id] = index

            reordered = [site for site in sites if site.get('id') in order_map]
            reordered.sort(key=lambda site: order_map.get(site.get('id'), len(order_map)))
            reordered.extend(site for site in sites if site.get('id') not in order_map)

            data['sites'] = reordered
            data = normalize_sites_config(data)
            save_sites_config(data)
            return jsonify({'success': True})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/sites/<site_id>/products', methods=['DELETE'])
    def delete_site_products(site_id):
        try:
            removed = storage.delete_site_products(site_id)
            return jsonify({'success': True, 'site_id': site_id, 'removed': int(removed or 0)})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/crawl/run', methods=['POST'])
    def run_all_crawls():
        task = task_manager.create_task()
        return jsonify({
            'success': True,
            'task_id': task['task_id'],
            'status': task['status'],
            'message': 'All-site crawl started'
        })

    @app.route('/api/crawl/run/<site_id>', methods=['POST'])
    def run_site_crawl(site_id):
        try:
            data = load_sites_config()
            sites = data.get('sites', [])
            site_exists = any(site.get('id') == site_id for site in sites)
            if not site_exists:
                return jsonify({'error': 'Site not found'}), 404
        except Exception as error:
            return jsonify({'error': str(error)}), 500

        task = task_manager.create_task(site_id)
        return jsonify({
            'success': True,
            'task_id': task['task_id'],
            'status': task['status'],
            'message': 'Site crawl started'
        })

    @app.route('/api/crawl/tasks/<task_id>')
    def get_crawl_task(task_id):
        task = task_manager.get_task(task_id)
        if not task:
            return jsonify({'error': 'Task not found'}), 404
        return jsonify(task)

    @app.route('/api/monitor/settings', methods=['GET'])
    def get_monitor_settings():
        return jsonify(monitor_manager.get_monitor_settings())

    @app.route('/api/monitor/settings', methods=['PUT'])
    def update_monitor_settings():
        try:
            settings = monitor_manager.update_monitor_settings(request.json or {})
            return jsonify({'success': True, 'settings': settings})
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/monitor/sites', methods=['GET'])
    def get_monitor_sites():
        try:
            return jsonify(monitor_manager.list_site_monitor_settings())
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/monitor/sites/<site_id>', methods=['PUT'])
    def update_monitor_site(site_id):
        try:
            settings = monitor_manager.update_site_monitor_settings(site_id, request.json or {})
            return jsonify({'success': True, 'settings': settings})
        except ValueError:
            return jsonify({'error': 'Site not found'}), 404
        except Exception as error:
            return jsonify({'error': str(error)}), 500

    @app.route('/api/monitor/scans')
    def get_monitor_scans():
        limit = request.args.get('limit', 50, type=int)
        return jsonify(monitor_manager.list_scan_results(limit=limit))

    @app.route('/api/monitor/notifications')
    def get_monitor_notifications():
        limit = request.args.get('limit', 50, type=int)
        return jsonify(monitor_manager.list_notifications(limit=limit))

    @app.route('/api/monitor/run', methods=['POST'])
    def run_monitor_all():
        task = monitor_manager.create_task()
        return jsonify({
            'success': True,
            'task_id': task['task_id'],
            'status': task['status'],
            'message': 'Monitor scan started'
        })

    @app.route('/api/monitor/run/<site_id>', methods=['POST'])
    def run_monitor_site(site_id):
        try:
            site_exists = any(site.get('site_id') == site_id for site in monitor_manager.list_site_monitor_settings())
            if not site_exists:
                return jsonify({'error': 'Site not found'}), 404
        except Exception as error:
            return jsonify({'error': str(error)}), 500

        task = monitor_manager.create_task(site_id=site_id)
        return jsonify({
            'success': True,
            'task_id': task['task_id'],
            'status': task['status'],
            'message': 'Monitor site scan started'
        })

    @app.route('/api/monitor/tasks/<task_id>')
    def get_monitor_task(task_id):
        task = monitor_manager.get_task(task_id)
        if not task:
            return jsonify({'error': 'Task not found'}), 404
        return jsonify(task)

    return app
