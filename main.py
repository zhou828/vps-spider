# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import argparse
import json
import logging
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from storage.factory import create_storage
from spider.runner import SpiderRunner

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_config():
    with open('config/config.json', 'r', encoding='utf-8') as f:
        return json.load(f)


def run_spider(site_id=None):
    config = load_config()
    storage = create_storage(config)
    spider = SpiderRunner(config, storage)

    logger.info("Starting VPS data collection...")
    results = spider.run(site_id)

    logger.info(f"Collection complete, got {len(results)} products")
    storage.close()

    return results


def run_scheduler():
    config = load_config()
    scheduler_config = config.get('scheduler', {})

    if not scheduler_config.get('enabled', False):
        logger.info("Scheduler not enabled")
        return

    import time
    interval = scheduler_config.get('interval_hours', 6)

    logger.info(f"Starting scheduler, runs every {interval} hours")

    while True:
        storage = create_storage(config)
        spider = SpiderRunner(config, storage)

        try:
            results = spider.run()
            logger.info(f"Collection complete, got {len(results)} products")
        except Exception as e:
            logger.error(f"Collection failed: {e}")
        finally:
            storage.close()

        time.sleep(interval * 3600)


def run_web():
    config = load_config()
    storage = create_storage(config)
    app = create_app(storage, config_loader=load_config, storage_factory=create_storage)

    web_config = config.get('web', {})
    host = web_config.get('host', '0.0.0.0')
    port = web_config.get('port', 5000)
    debug = web_config.get('debug', True)

    logger.info(f"Starting Web service: http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)


def list_sites():
    config = load_config()
    storage = create_storage(config)
    spider = SpiderRunner(config, storage)

    sites = spider.get_sites()
    print("\nConfigured sites:")
    print("-" * 50)
    for site in sites:
        print("  {0:15} - {1}".format(site['id'], site['name']))
    print("-" * 50)

    storage.close()


def add_site(site_id, site_name, site_url):
    config = load_config()
    storage = create_storage(config)
    spider = SpiderRunner(config, storage)

    site_config = {
        "id": site_id,
        "name": site_name,
        "url": site_url,
        "enabled": True,
        "selectors": {
            "product": ".product-item, .plan, .pricing-table",
            "name": "h3, .plan-name, .title::text",
            "price": ".price, .amount::text",
            "cpu": ".cpu, .spec-cpu::text",
            "ram": ".ram, .spec-ram::text",
            "disk": ".disk, .spec-disk::text",
            "bandwidth": ".bandwidth, .spec-bandwidth::text",
            "location": ".location, .datacenter::text",
            "link": "a::attr(href)"
        }
    }

    if spider.add_site(site_config):
        print("Site added successfully: {0}".format(site_name))
    else:
        print("Site add failed, possibly ID already exists")

    storage.close()


def remove_site(site_id):
    config = load_config()
    storage = create_storage(config)
    spider = SpiderRunner(config, storage)

    if spider.delete_site(site_id):
        print("Site deleted successfully: {0}".format(site_id))
    else:
        print("Site delete failed, site not found")

    storage.close()


def main():
    parser = argparse.ArgumentParser(description='VPS Monitor')
    subparsers = parser.add_subparsers(dest='command', help='Commands')

    spider_parser = subparsers.add_parser('run', help='Run spider')
    spider_parser.add_argument('--site', type=str, help='Site ID')

    subparsers.add_parser('schedule', help='Run scheduler')
    subparsers.add_parser('web', help='Start web service')
    subparsers.add_parser('sites', help='List all sites')

    add_parser = subparsers.add_parser('add', help='Add site')
    add_parser.add_argument('id', help='Site ID')
    add_parser.add_argument('name', help='Site name')
    add_parser.add_argument('url', help='Site URL')

    del_parser = subparsers.add_parser('remove', help='Remove site')
    del_parser.add_argument('id', help='Site ID')

    args = parser.parse_args()

    if args.command == 'run':
        run_spider(args.site)
    elif args.command == 'schedule':
        run_scheduler()
    elif args.command == 'web':
        run_web()
    elif args.command == 'sites':
        list_sites()
    elif args.command == 'add':
        add_site(args.id, args.name, args.url)
    elif args.command == 'remove':
        remove_site(args.id)
    else:
        parser.print_help()


if __name__ == '__main__':
    from web.app import create_app
    main()
