# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen


class WebhookNotifierBase(object):
    timeout_seconds = 10

    def post_json(self, url, payload):
        request = Request(url=url, data=json.dumps(payload).encode('utf-8'))
        request.add_header('Content-Type', 'application/json')
        response = urlopen(request, timeout=self.timeout_seconds)
        body = response.read().decode('utf-8', errors='ignore')
        return {
            'success': 200 <= getattr(response, 'status', response.getcode()) < 300,
            'response': body
        }
