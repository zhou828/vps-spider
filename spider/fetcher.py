# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import requests
import logging
import time

logger = logging.getLogger(__name__)


class Fetcher:
    def __init__(self, timeout=30, retry=3, user_agent=None):
        self.timeout = timeout
        self.retry = retry
        self.user_agent = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent
        })

    def fetch(self, url):
        for attempt in range(self.retry):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()
                return response.text
            except requests.RequestException as e:
                logger.warning("Fetch failed (attempt {0}/{1}): {2} - {3}".format(
                    attempt + 1, self.retry, url, e))
                if attempt < self.retry - 1:
                    time.sleep(2 ** attempt)
        return None

    def fetch_json(self, url, method='GET', payload=None, headers=None):
        request_headers = {}
        if headers:
            request_headers.update(headers)

        for attempt in range(self.retry):
            try:
                response = self.session.request(
                    method=method,
                    url=url,
                    json=payload,
                    headers=request_headers,
                    timeout=self.timeout
                )
                response.raise_for_status()
                return response.json()
            except (requests.RequestException, ValueError) as e:
                logger.warning("Fetch JSON failed (attempt {0}/{1}): {2} - {3}".format(
                    attempt + 1, self.retry, url, e))
                if attempt < self.retry - 1:
                    time.sleep(2 ** attempt)
        return None
