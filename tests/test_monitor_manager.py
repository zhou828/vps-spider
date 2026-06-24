import unittest

from monitor.manager import MonitorManager


class MonitorManagerNormalizeTest(unittest.TestCase):
    def test_normalize_crawl_products_accepts_runner_style_payload(self):
        manager = MonitorManager(lambda: {}, lambda config: None)

        products = [{"name": "VMISS Test", "price": 1.23}]
        result = manager._normalize_crawl_products({
            "products": products,
            "snapshot_complete": True,
            "replace_locations": []
        })

        self.assertEqual(result, products)

    def test_normalize_crawl_products_accepts_plain_list(self):
        manager = MonitorManager(lambda: {}, lambda config: None)

        products = [{"name": "Generic Test", "price": 2.34}]

        self.assertEqual(manager._normalize_crawl_products(products), products)


if __name__ == '__main__':
    unittest.main()
