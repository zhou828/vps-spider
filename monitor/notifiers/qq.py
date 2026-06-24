# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from .base import WebhookNotifierBase


class QQNotifier(WebhookNotifierBase):
    def send(self, channel_config, message):
        webhook_url = (channel_config or {}).get('webhook_url', '').strip()
        if not webhook_url:
            return {'success': False, 'error': 'Missing QQ webhook url'}

        result = self.post_json(webhook_url, {
            'msg_type': 'text',
            'content': {'text': message}
        })
        if not result.get('success'):
            result['error'] = result.get('response') or 'QQ webhook request failed'
        return result
