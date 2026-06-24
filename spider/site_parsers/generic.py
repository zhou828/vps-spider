# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import logging


logger = logging.getLogger(__name__)


def crawl_site(fetcher, parser, site):
    url = site.get('url')
    html = fetcher.fetch(url)

    if not html:
        logger.warning("Cannot fetch page: %s", url)
        return []

    return parser.parse(html, site)
