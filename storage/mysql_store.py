# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import logging
from datetime import datetime, timedelta
from .base import StorageBase

logger = logging.getLogger(__name__)

try:
    import pymysql
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False
    logger.warning("pymysql not installed, MySQL support disabled")


class MySQLStorage(StorageBase):
    def __init__(self, host='localhost', port=3306, user='root', password='', database='vps_spider'):
        if not MYSQL_AVAILABLE:
            raise ImportError("pymysql not installed")

        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.conn = None
        self.init()

    def init(self):
        self.conn = pymysql.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            charset='utf8mb4'
        )

        cursor = self.conn.cursor()
        cursor.execute("CREATE DATABASE IF NOT EXISTS {0}".format(self.database))
        cursor.execute("USE {0}".format(self.database))

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS vps_products (
                id INT AUTO_INCREMENT PRIMARY KEY,
                site_id VARCHAR(50) NOT NULL,
                site_name VARCHAR(100) NOT NULL,
                name VARCHAR(255) NOT NULL,
                price DECIMAL(10,2) NOT NULL,
                currency VARCHAR(10) DEFAULT 'USD',
                billing_cycle VARCHAR(20) DEFAULT '',
                cpu VARCHAR(100),
                ram VARCHAR(100),
                disk VARCHAR(100),
                bandwidth VARCHAR(100),
                location VARCHAR(100),
                availability_status VARCHAR(20) DEFAULT 'unknown',
                link TEXT,
                created_at DATETIME NOT NULL,
                INDEX idx_site_id (site_id),
                INDEX idx_created_at (created_at)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                site_id VARCHAR(50) NOT NULL,
                site_name VARCHAR(100) NOT NULL,
                name VARCHAR(255) NOT NULL,
                price DECIMAL(10,2) NOT NULL,
                currency VARCHAR(10) DEFAULT 'USD',
                recorded_at DATETIME NOT NULL,
                INDEX idx_site_id (site_id),
                INDEX idx_recorded_at (recorded_at)
            )
        ''')

        try:
            cursor.execute("ALTER TABLE vps_products ADD COLUMN billing_cycle VARCHAR(20) DEFAULT ''")
        except Exception:
            pass
        try:
            cursor.execute("ALTER TABLE vps_products ADD COLUMN availability_status VARCHAR(20) DEFAULT 'unknown'")
        except Exception:
            pass

        self.conn.commit()
        logger.info("MySQL database initialized: {0}".format(self.database))

    def save_vps(self, vps_data):
        cursor = self.conn.cursor()

        cursor.execute('''
            INSERT INTO vps_products
            (site_id, site_name, name, price, currency, billing_cycle, cpu, ram, disk, bandwidth, location, availability_status, link, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
            VALUES (%s, %s, %s, %s, %s, %s)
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
                query += " AND site_id = %s"
                params.append(filters['site_id'])

            if filters.get('site_name'):
                query += " AND site_name LIKE %s"
                params.append("%{0}%".format(filters['site_name']))

            if filters.get('name'):
                query += " AND name LIKE %s"
                params.append("%{0}%".format(filters['name']))

            if filters.get('min_price') is not None:
                query += " AND price >= %s"
                params.append(filters['min_price'])

            if filters.get('max_price') is not None:
                query += " AND price <= %s"
                params.append(filters['max_price'])

            if filters.get('cpu'):
                query += " AND cpu LIKE %s"
                params.append("%{0}%".format(filters['cpu']))

            if filters.get('ram'):
                query += " AND ram LIKE %s"
                params.append("%{0}%".format(filters['ram']))

            if filters.get('availability_status'):
                query += " AND availability_status = %s"
                params.append(filters['availability_status'])

        count_query = query.replace('SELECT *', 'SELECT COUNT(*)')
        cursor.execute(count_query, params)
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

        items = []
        for row in rows:
            items.append({
                'id': row[0],
                'site_id': row[1],
                'site_name': row[2],
                'name': row[3],
                'price': float(row[4]) if row[4] else 0,
                'currency': row[5],
                'billing_cycle': row[6] or '',
                'cpu': row[7],
                'ram': row[8],
                'disk': row[9],
                'bandwidth': row[10],
                'location': row[11],
                'availability_status': row[12] or 'unknown',
                'link': row[13],
                'created_at': row[14].isoformat() if row[14] else None
            })

        return {
            'items': items,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }

    def get_vps_by_id(self, vps_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM vps_products WHERE id = %s", (vps_id,))
        row = cursor.fetchone()
        if row:
            return {
                'id': row[0],
                'site_id': row[1],
                'site_name': row[2],
                'name': row[3],
                'price': float(row[4]) if row[4] else 0,
                'currency': row[5],
                'billing_cycle': row[6] or '',
                'cpu': row[7],
                'ram': row[8],
                'disk': row[9],
                'bandwidth': row[10],
                'location': row[11],
                'availability_status': row[12] or 'unknown',
                'link': row[13],
                'created_at': row[14].isoformat() if row[14] else None
            }
        return None

    def get_sites(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT DISTINCT site_id, site_name FROM vps_products ORDER BY site_name")
        rows = cursor.fetchall()
        return [{'site_id': row[0], 'site_name': row[1]} for row in rows]

    def get_site_product_counts(self):
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT site_id, COUNT(*) AS product_count
            FROM vps_products
            GROUP BY site_id
        """)
        rows = cursor.fetchall()
        return {row[0]: row[1] for row in rows}

    def get_price_history(self, site_id=None, days=30):
        cursor = self.conn.cursor()

        query = '''
            SELECT site_id, site_name, name, price, recorded_at
            FROM price_history
            WHERE recorded_at >= %s
        '''
        params = [(datetime.now() - timedelta(days=days)).isoformat()]

        if site_id:
            query += " AND site_id = %s"
            params.append(site_id)

        query += " ORDER BY recorded_at ASC"

        cursor.execute(query, params)
        rows = cursor.fetchall()

        return [{
            'site_id': row[0],
            'site_name': row[1],
            'name': row[2],
            'price': float(row[3]) if row[3] else 0,
            'recorded_at': row[4].isoformat() if row[4] else None
        } for row in rows]

    def sync_monitor_result(self, site_id, site_name, products, scanned_at, availability_status):
        cursor = self.conn.cursor()

        if products:
            cursor.execute("DELETE FROM vps_products WHERE site_id = %s", (site_id,))
            for product in products:
                normalized = dict(product)
                normalized['site_id'] = site_id
                normalized['site_name'] = site_name
                normalized['created_at'] = scanned_at
                normalized['availability_status'] = normalized.get('availability_status') or availability_status or 'unknown'

                cursor.execute('''
                    INSERT INTO vps_products
                    (site_id, site_name, name, price, currency, billing_cycle, cpu, ram, disk, bandwidth, location, availability_status, link, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                    WHERE site_id = %s AND name = %s AND DATE(recorded_at) = DATE(%s)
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
                        SET site_name = %s, price = %s, currency = %s, recorded_at = %s
                        WHERE id = %s
                        ''',
                        (
                            site_name,
                            normalized.get('price', 0),
                            normalized.get('currency', 'USD'),
                            scanned_at,
                            history_row[0]
                        )
                    )
                else:
                    cursor.execute(
                        '''
                        INSERT INTO price_history
                        (site_id, site_name, name, price, currency, recorded_at)
                        VALUES (%s, %s, %s, %s, %s, %s)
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
                "UPDATE vps_products SET availability_status = %s, created_at = %s WHERE site_id = %s",
                ('out_of_stock', scanned_at, site_id)
            )

        self.conn.commit()

    def delete_site_snapshot(self, site_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM vps_products WHERE site_id = %s", (site_id,))
        self.conn.commit()
        return cursor.rowcount

    def delete_site_locations(self, site_id, locations):
        location_list = [location for location in (locations or []) if location]
        if not location_list:
            return 0

        placeholders = ", ".join(["%s"] * len(location_list))
        params = [site_id] + location_list
        cursor = self.conn.cursor()
        cursor.execute(
            "DELETE FROM vps_products WHERE site_id = %s AND location IN ({0})".format(placeholders),
            params
        )
        self.conn.commit()
        return cursor.rowcount

    def delete_site_products(self, site_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM price_history WHERE site_id = %s", (site_id,))
        cursor.execute("DELETE FROM vps_products WHERE site_id = %s", (site_id,))
        self.conn.commit()
        return cursor.rowcount

    def delete_vps(self, vps_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT site_id, name, price, created_at FROM vps_products WHERE id = %s", (vps_id,))
        row = cursor.fetchone()
        if not row:
            return False

        cursor.execute(
            "DELETE FROM price_history WHERE site_id = %s AND name = %s AND price = %s AND recorded_at = %s",
            (row[0], row[1], row[2], row[3])
        )
        cursor.execute("DELETE FROM vps_products WHERE id = %s", (vps_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def close(self):
        if self.conn:
            self.conn.close()
