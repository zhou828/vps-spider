# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from .generic import crawl_site as crawl_generic_site
from .racknerd import crawl_site as crawl_racknerd_site
from .rabisu import crawl_site as crawl_rabisu_site
from .vmiss import crawl_site as crawl_vmiss_site
from .vmrack import crawl_site as crawl_vmrack_site


SITE_CRAWLERS = {
    'racknerd': crawl_racknerd_site,
    'rabisu': crawl_rabisu_site,
    'vmiss': crawl_vmiss_site,
    'vmrack': crawl_vmrack_site
}


def get_site_crawler(site_id):
    return SITE_CRAWLERS.get(site_id, crawl_generic_site)
