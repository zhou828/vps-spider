# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import logging
import os
import sqlite3
from datetime import datetime, timedelta

from .base import StorageBase


logger = logging.getLogger(__name__)


class SQLiteStorage(StorageBase):
    def __init__(self, db_path='data/vps.db'):
        self.db_path = db_path
        self.conn = None
        self.init()

    def init(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS vps_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                site_name TEXT NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                currency TEXT DEFAULT 'USD',
                billing_cycle TEXT DEFAULT '',
                cpu TEXT,
                ram TEXT,
                disk TEXT,
                bandwidth TEXT,
                location TEXT,
                availability_status TEXT DEFAULT 'unknown',
                link TEXT,
                created_at TEXT NOT NULL
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                site_name TEXT NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                currency TEXT DEFAULT 'USD',
                recorded_at TEXT NOT NULL
            )
        ''')

        self._ensure_column(cursor, 'vps_products', 'billing_cycle', "TEXT DEFAULT ''")
        self._ensure_column(cursor, 'vps_products', 'availability_status', "TEXT DEFAULT 'unknown'")
        self.conn.commit()
        logger.info("SQLite database initialized: %s", self.db_path)

    def _ensure_column(self, cursor, table_name, column_name, column_definition):
        cursor.execute("PRAGMA table_info({0})".format(table_name))
        columns = [row['name'] for row in cursor.fetchall()]
        if column_name in columns:
            return
        cursor.execute(
            "ALTER TABLE {0} ADD COLUMN {1} {2}".format(table_name, column_name, column_definition)
        )

    def save_vps(self, vps_data):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT INTO vps_products
            (site_id, site_name, name, price, currency, billing_cycle, cpu, ram, disk, bandwidth, location, availability_status, link, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            vps_data.get('site_id'),
            vps_data.get('site_name'),
            vps_data.get('name'),
            vps_data.get('price', 0),
            vps_data.get('currency', 'USD'),
            vps_data.get('billing_cycle', ''),
            vps_data.get('cpu', ''),
            vps_data.get('ram', ''),
            vps_data.get('disk', ''),
            vps_data.get('bandwidth', ''),
            vps_data.get('location', ''),
            vps_data.get('availability_status', 'unknown'),
            vps_data.get('link', ''),
            vps_data.get('created_at', datetime.now().isoformat())
        ))

        cursor.execute('''
            INSERT INTO price_history
            (site_id, site_name, name, price, currency, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            vps_data.get('site_id'),
            vps_data.get('site_name'),
            vps_data.get('name'),
            vps_data.get('price', 0),
            vps_data.get('currency', 'USD'),
            vps_data.get('created_at', datetime.now().isoformat())
        ))

        self.conn.commit()
        return cursor.lastrowid

    def get_vps_list(self, filters=None, page=1, page_size=20, sort_by='price', sort_order='asc'):
        cursor = self.conn.cursor()
        query = "SELECT * FROM vps_products WHERE 1=1"
        params = []

        if filters:
            if filters.get('site_id'):
                query += " AND site_id = ?"
                params.append(filters['site_id'])
            if filters.get('site_name'):
                query += " AND site_name LIKE ?"
                params.append("%{0}%".format(filters['site_name']))
            if filters.get('name'):
                query += " AND name LIKE ?"
                params.append("%{0}%".format(filters['name']))
            if filters.get('min_price') is not None:
                query += " AND price >= ?"
                params.append(filters['min_price'])
            if filters.get('max_price') is not None:
                query += " AND price <= ?"
                params.append(filters['max_price'])
            if filters.get('cpu'):
                query += " AND cpu LIKE ?"
                params.append("%{0}%".format(filters['cpu']))
            if filters.get('ram'):
                query += " AND ram LIKE ?"
                params.append("%{0}%".format(filters['ram']))
            if filters.get('availability_status'):
                query += " AND availability_status = ?"
                params.append(filters['availability_status'])

        cursor.execute("SELECT COUNT(*) FROM ({0})".format(query), params)
        total = cursor.fetchone()[0]

        sort_mapping = {
            'price': 'price',
            'site_name': 'site_name',
            'name': 'name',
            'location': 'location',
            'created_at': 'created_at'
        }
        sort_column = sort_mapping.get(sort_by, 'price')
        normalized_order = 'ASC' if str(sort_order).lower() != 'desc' else 'DESC'
        offset = (page - 1) * page_size
        query += " ORDER BY {0} {1}, created_at DESC LIMIT {2} OFFSET {3}".format(
            sort_column, normalized_order, page_size, offset
        )
        cursor.execute(query, params)
        rows = cursor.fetchall()

        return {
            'items': [dict(row) for row in rows],
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }

    def get_vps_by_id(self, vps_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM vps_products WHERE id = ?", (vps_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_sites(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT DISTINCT site_id, site_name FROM vps_products ORDER BY site_name")
        rows = cursor.fetchall()
        return [{'site_id': row['site_id'], 'site_name': row['site_name']} for row in rows]

    def get_site_product_counts(self):
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT site_id, COUNT(*) AS product_count
            FROM vps_products
            GROUP BY site_id
        """)
        rows = cursor.fetchall()
        return {row['site_id']: row['product_count'] for row in rows}

    def get_price_history(self, site_id=None, days=30):
        cursor = self.conn.cursor()
        query = '''
            SELECT site_id, site_name, name, price, recorded_at
            FROM price_history
            WHERE recorded_at >= ?
        '''
        params = [(datetime.now() - timedelta(days=days)).isoformat()]

        if site_id:
            query += " AND site_id = ?"
            params.append(site_id)

        query += " ORDER BY recorded_at ASC"
        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def sync_monitor_result(self, site_id, site_name, products, scanned_at, availability_status):
        cursor = self.conn.cursor()

        if products:
            cursor.execute("DELETE FROM vps_products WHERE site_id = ?", (site_id,))
            for product in products:
                normalized = dict(product)
                normalized['site_id'] = site_id
                normalized['site_name'] = site_name
                normalized['created_at'] = scanned_at
                normalized['availability_status'] = normalized.get('availability_status') or availability_status or 'unknown'

                cursor.execute('''
                    INSERT INTO vps_products
                    (site_id, site_name, name, price, currency, billing_cycle, cpu, ram, disk, bandwidth, location, availability_status, link, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    normalized.get('site_id'),
                    normalized.get('site_name'),
                    normalized.get('name'),
                    normalized.get('price', 0),
                    normalized.get('currency', 'USD'),
                    normalized.get('billing_cycle', ''),
                    normalized.get('cpu', ''),
                    normalized.get('ram', ''),
                    normalized.get('disk', ''),
                    normalized.get('bandwidth', ''),
                    normalized.get('location', ''),
                    normalized.get('availability_status', 'unknown'),
                    normalized.get('link', ''),
                    normalized.get('created_at')
                ))

                cursor.execute(
                    '''
                    SELECT id FROM price_history
                    WHERE site_id = ? AND name = ? AND substr(recorded_at, 1, 10) = substr(?, 1, 10)
                    ORDER BY recorded_at DESC
                    LIMIT 1
                    ''',
                    (site_id, normalized.get('name'), scanned_at)
                )
                history_row = cursor.fetchone()
                if history_row:
                    cursor.execute(
                        '''
                        UPDATE price_history
                        SET site_name = ?, price = ?, currency = ?, recorded_at = ?
                        WHERE id = ?
                        ''',
                        (
                            site_name,
                            normalized.get('price', 0),
                            normalized.get('currency', 'USD'),
                            scanned_at,
                            history_row['id']
                        )
                    )
                else:
                    cursor.execute(
                        '''
                        INSERT INTO price_history
                        (site_id, site_name, name, price, currency, recorded_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ''',
                        (
                            site_id,
                            site_name,
                            normalized.get('name'),
                            normalized.get('price', 0),
                            normalized.get('currency', 'USD'),
                            scanned_at
                        )
                    )
        elif availability_status == 'out_of_stock':
            cursor.execute(
                "UPDATE vps_products SET availability_status = ?, created_at = ? WHERE site_id = ?",
                ('out_of_stock', scanned_at, site_id)
            )

        self.conn.commit()

    def delete_site_snapshot(self, site_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM vps_products WHERE site_id = ?", (site_id,))
        self.conn.commit()
        return cursor.rowcount

    def delete_site_locations(self, site_id, locations):
        location_list = [location for location in (locations or []) if location]
        if not location_list:
            return 0

        placeholders = ", ".join(["?"] * len(location_list))
        params = [site_id] + location_list
        cursor = self.conn.cursor()
        cursor.execute(
            "DELETE FROM vps_products WHERE site_id = ? AND location IN ({0})".format(placeholders),
            params
        )
        self.conn.commit()
        return cursor.rowcount

    def delete_site_products(self, site_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM price_history WHERE site_id = ?", (site_id,))
        cursor.execute("DELETE FROM vps_products WHERE site_id = ?", (site_id,))
        self.conn.commit()
        return cursor.rowcount

    def delete_vps(self, vps_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT site_id, name, price, created_at FROM vps_products WHERE id = ?", (vps_id,))
        row = cursor.fetchone()
        if not row:
            return False

        cursor.execute(
            "DELETE FROM price_history WHERE site_id = ? AND name = ? AND price = ? AND recorded_at = ?",
            (row['site_id'], row['name'], row['price'], row['created_at'])
        )
        cursor.execute("DELETE FROM vps_products WHERE id = ?", (vps_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def close(self):
        if self.conn:
            self.conn.close()
