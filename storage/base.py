# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from abc import ABC, abstractmethod


class StorageBase(ABC):
    @abstractmethod
    def init(self):
        pass

    @abstractmethod
    def save_vps(self, vps_data):
        pass

    @abstractmethod
    def get_vps_list(self, filters=None, page=1, page_size=20, sort_by='price', sort_order='asc'):
        pass

    @abstractmethod
    def get_vps_by_id(self, vps_id):
        pass

    @abstractmethod
    def get_sites(self):
        pass

    @abstractmethod
    def get_site_product_counts(self):
        pass

    @abstractmethod
    def get_price_history(self, site_id=None, days=30):
        pass

    @abstractmethod
    def sync_monitor_result(self, site_id, site_name, products, scanned_at, availability_status):
        pass

    @abstractmethod
    def delete_site_snapshot(self, site_id):
        pass

    @abstractmethod
    def delete_site_locations(self, site_id, locations):
        pass

    @abstractmethod
    def delete_site_products(self, site_id):
        pass

    @abstractmethod
    def delete_vps(self, vps_id):
        pass

    @abstractmethod
    def close(self):
        pass
