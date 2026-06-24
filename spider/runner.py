# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import logging
from datetime import datetime

from .fetcher import Fetcher
from .parser import Parser
from .site_parsers import get_site_crawler

logger = logging.getLogger(__name__)


class SpiderRunner:
    def __init__(self, config, storage):
        self.config = config
        self.storage = storage
        self.fetcher = Fetcher(
            timeout=config.get('spider', {}).get('timeout', 30),
            retry=config.get('spider', {}).get('retry', 3),
            user_agent=config.get('spider', {}).get('user_agent')
        )
        self.parser = Parser()
        self.sites = self._load_sites()

    def _load_sites(self):
        try:
            with open('config/sites.json', 'r', encoding='utf-8') as f:
                data = json.load(f)
                return [s for s in data.get('sites', []) if s.get('enabled', True)]
        except Exception as e:
            logger.error("Load sites config failed: {0}".format(e))
            return []

    def run(self, site_id=None):
        results = []

        sites_to_crawl = []
        if site_id:
            sites_to_crawl = [s for s in self.sites if s['id'] == site_id]
            if not sites_to_crawl:
                logger.warning("Site not found: {0}".format(site_id))
                return results
        else:
            sites_to_crawl = self.sites

        for site in sites_to_crawl:
            logger.info("Starting crawl: {0} ({1})".format(site['name'], site['url']))
            try:
                crawl_result = self._crawl_site(site)
                products, crawl_meta = self._normalize_crawl_result(crawl_result)
                logger.info("Crawl complete: {0} - got {1} products".format(
                    site['name'], len(products)))

                if products:
                    self._replace_existing_snapshot(site['id'], crawl_meta)

                for product in products:
                    product['created_at'] = datetime.now().isoformat()
                    self.storage.save_vps(product)

                results.extend(products)
            except Exception as e:
                logger.error("Crawl failed: {0} - {1}".format(site['name'], e))

        return results

    def _crawl_site(self, site):
        crawler = get_site_crawler(site.get('id'))
        return crawler(self.fetcher, self.parser, site)

    def _normalize_crawl_result(self, crawl_result):
        if isinstance(crawl_result, dict):
            products = crawl_result.get('products') or []
            meta = {
                'snapshot_complete': crawl_result.get('snapshot_complete', True),
                'replace_locations': crawl_result.get('replace_locations') or []
            }
            return products, meta
        return crawl_result or [], {'snapshot_complete': True, 'replace_locations': []}

    def _replace_existing_snapshot(self, site_id, crawl_meta):
        if crawl_meta.get('snapshot_complete', True):
            self.storage.delete_site_snapshot(site_id)
            return

        replace_locations = crawl_meta.get('replace_locations') or []
        if replace_locations:
            self.storage.delete_site_locations(site_id, replace_locations)

    def get_sites(self):
        return self.sites

    def add_site(self, site_config):
        try:
            with open('config/sites.json', 'r', encoding='utf-8') as f:
                data = json.load(f)

            existing_ids = [s['id'] for s in data.get('sites', [])]
            if site_config['id'] in existing_ids:
                logger.warning("Site ID already exists: {0}".format(site_config['id']))
                return False

            data['sites'].append(site_config)

            with open('config/sites.json', 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            self.sites = self._load_sites()
            return True
        except Exception as e:
            logger.error("Add site failed: {0}".format(e))
            return False

    def update_site(self, site_id, site_config):
        try:
            with open('config/sites.json', 'r', encoding='utf-8') as f:
                data = json.load(f)

            updated = False
            for i, site in enumerate(data.get('sites', [])):
                if site['id'] == site_id:
                    data['sites'][i].update(site_config)
                    updated = True
                    break

            if not updated:
                logger.warning("Site not found: {0}".format(site_id))
                return False

            with open('config/sites.json', 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            self.sites = self._load_sites()
            return True
        except Exception as e:
            logger.error("Update site failed: {0}".format(e))
            return False

    def delete_site(self, site_id):
        try:
            with open('config/sites.json', 'r', encoding='utf-8') as f:
                data = json.load(f)

            original_count = len(data.get('sites', []))
            data['sites'] = [s for s in data.get('sites', []) if s['id'] != site_id]

            if len(data['sites']) == original_count:
                logger.warning("Site not found: {0}".format(site_id))
                return False

            with open('config/sites.json', 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            self.sites = self._load_sites()
            return True
        except Exception as e:
            logger.error("Delete site failed: {0}".format(e))
            return False
