# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import json
import logging
from .sqlite_store import SQLiteStorage
from .json_store import JSONStorage
from .mysql_store import MySQLStorage

logger = logging.getLogger(__name__)


def create_storage(config):
    storage_type = config.get('storage', {}).get('type', 'sqlite')

    if storage_type == 'sqlite':
        db_path = config.get('storage', {}).get('path', 'data/vps.db')
        return SQLiteStorage(db_path)

    elif storage_type == 'json':
        file_path = config.get('storage', {}).get('path', 'data/vps.json')
        return JSONStorage(file_path)

    elif storage_type == 'mysql':
        mysql_config = config.get('storage', {})
        return MySQLStorage(
            host=mysql_config.get('host', 'localhost'),
            port=mysql_config.get('port', 3306),
            user=mysql_config.get('user', 'root'),
            password=mysql_config.get('password', ''),
            database=mysql_config.get('database', 'vps_spider')
        )

    elif storage_type == 'postgresql':
        logger.warning("PostgreSQL not implemented, using SQLite")
        return SQLiteStorage('data/vps.db')

    else:
        logger.warning("Unknown storage type: {0}, using SQLite".format(storage_type))
        return SQLiteStorage('data/vps.db')