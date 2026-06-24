# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from .base import WebhookNotifierBase


class WeComNotifier(WebhookNotifierBase):
    def send(self, channel_config, message):
        webhook_url = (channel_config or {}).get('webhook_url', '').strip()
        if not webhook_url:
            return {'success': False, 'error': 'Missing WeCom webhook url'}

        result = self.post_json(webhook_url, {
            'msgtype': 'text',
            'text': {'content': message}
        })
        if not result.get('success'):
            result['error'] = result.get('response') or 'WeCom webhook request failed'
        return result
