# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from .qq import QQNotifier
from .telegram import TelegramNotifier
from .wecom import WeComNotifier


def get_notifier(channel_name):
    mapping = {
        'telegram': TelegramNotifier(),
        'qq': QQNotifier(),
        'wecom': WeComNotifier()
    }
    return mapping.get(channel_name)
