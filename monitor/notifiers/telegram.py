# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from .base import WebhookNotifierBase


class TelegramNotifier(WebhookNotifierBase):
    def send(self, channel_config, message):
        bot_token = (channel_config or {}).get('bot_token', '').strip()
        chat_id = (channel_config or {}).get('chat_id', '').strip()
        if not bot_token or not chat_id:
            return {'success': False, 'error': 'Missing Telegram bot token or chat id'}

        url = 'https://api.telegram.org/bot{0}/sendMessage'.format(bot_token)
        result = self.post_json(url, {
            'chat_id': chat_id,
            'text': message
        })
        if not result.get('success'):
            result['error'] = result.get('response') or 'Telegram request failed'
        return result
