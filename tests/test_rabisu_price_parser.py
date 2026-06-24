import unittest

from spider.site_parsers.rabisu import _extract_cycle_prices, _extract_price


class RabisuPriceParserTest(unittest.TestCase):
    def test_extract_cycle_prices_accepts_currency_and_comma_format(self):
        price_block = type('PriceBlock', (), {
            'get': lambda self, name: {
                'data-monthly': '\u00a520,27',
                'data-quarterly': 'CNY 18,83',
                'data-semiannually': '17.78',
                'data-annually': '16.73'
            }.get(name)
        })()

        prices = _extract_cycle_prices(price_block)

        self.assertEqual(prices['data-monthly'], 20.27)
        self.assertEqual(prices['data-quarterly'], 18.83)

    def test_extract_cycle_prices_prefers_button_price_and_discounts(self):
        price_block = type('PriceBlock', (), {
            'get': lambda self, name: {
                'data-monthly': '20.27',
                'data-quarterly': '18.83',
                'data-semiannually': '17.78',
                'data-annually': '16.73',
                'data-discount-monthly': '0',
                'data-discount-quarterly': '7',
                'data-discount-semiannually': '12',
                'data-discount-annually': '17'
            }.get(name)
        })()
        button = type('Button', (), {
            'get': lambda self, name: {
                'data-price': '2.99',
                'data-currency': 'USD'
            }.get(name)
        })()

        prices = _extract_cycle_prices(price_block, button)

        self.assertEqual(prices['data-monthly'], 2.99)
        self.assertEqual(prices['data-quarterly'], 2.78)
        self.assertEqual(prices['data-semiannually'], 2.63)
        self.assertEqual(prices['data-annually'], 2.48)

    def test_extract_price_handles_currency_symbols(self):
        self.assertEqual(_extract_price('\u00a516.73 /mo'), 16.73)
        self.assertEqual(_extract_price('CNY 20,27'), 20.27)


if __name__ == '__main__':
    unittest.main()
