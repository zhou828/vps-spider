import unittest

from bs4 import BeautifulSoup

from spider.site_parsers import get_site_crawler
from spider.site_parsers.racknerd import _build_product, _deduplicate_products


SITE = {
    "id": "racknerd",
    "name": "RackNerd",
}


class RackNerdParserTest(unittest.TestCase):
    def test_get_site_crawler_returns_racknerd_parser(self):
        crawler = get_site_crawler("racknerd")
        self.assertEqual(crawler.__module__, "spider.site_parsers.racknerd")

    def test_build_product_parses_card_layout(self):
        html = """
        <div class="pricing-table">
            <h3>1 GB KVM VPS</h3>
            <div class="price">$10.99 /year</div>
            <ul>
                <li>1 vCPU Core</li>
                <li>1 GB RAM</li>
                <li>17 GB NVMe SSD</li>
                <li>2 TB Transfer @ 1Gbps</li>
                <li>Location: Los Angeles, CA</li>
            </ul>
            <a href="/cart.php?a=add&pid=101">Order Now</a>
        </div>
        """
        block = BeautifulSoup(html, "html.parser").select_one(".pricing-table")

        product = _build_product(block, SITE, "https://www.racknerd.com/specials/")

        self.assertEqual(product["name"], "1 GB KVM VPS")
        self.assertEqual(product["price"], 10.99)
        self.assertEqual(product["billing_cycle"], "annually")
        self.assertEqual(product["cpu"], "1 vCPU Core")
        self.assertEqual(product["ram"], "1 GB RAM")
        self.assertEqual(product["disk"], "17 GB NVMe SSD")
        self.assertEqual(product["bandwidth"], "2 TB Transfer @ 1Gbps")
        self.assertEqual(product["location"], "Los Angeles, CA")
        self.assertEqual(product["availability_status"], "in_stock")
        self.assertEqual(product["link"], "https://www.racknerd.com/cart.php?a=add&pid=101")

    def test_build_product_parses_table_layout(self):
        html = """
        <table>
            <tr>
                <td>2 GB KVM VPS</td>
                <td>$19.88/year</td>
                <td>2 vCPU Cores</td>
                <td>2 GB RAM</td>
                <td>35 GB SSD</td>
                <td>4 TB Bandwidth @ 1Gbps</td>
                <td>Datacenter: Seattle</td>
                <td><a href="/cart.php?a=add&pid=202">Buy Now</a></td>
            </tr>
        </table>
        """
        block = BeautifulSoup(html, "html.parser").select_one("tr")

        product = _build_product(block, SITE, "https://www.racknerd.com/kvm-vps")

        self.assertEqual(product["name"], "2 GB KVM VPS")
        self.assertEqual(product["price"], 19.88)
        self.assertEqual(product["billing_cycle"], "annually")
        self.assertEqual(product["cpu"], "2 vCPU Cores")
        self.assertEqual(product["ram"], "2 GB RAM")
        self.assertEqual(product["disk"], "35 GB SSD")
        self.assertEqual(product["bandwidth"], "4 TB Bandwidth @ 1Gbps")
        self.assertEqual(product["location"], "Seattle")

    def test_build_product_uses_first_table_cell_as_name_when_row_has_no_heading(self):
        html = """
        <table class="plan-list">
            <tr>
                <td><em>512</em> MB RAM</td>
                <td>1 vCore</td>
                <td><b>30 GB</b> RAID-10 SSD</td>
                <td>500 GB @ 1Gbps</td>
                <td>1 Free IP</td>
                <td class="price">$26.99 /year</td>
                <td><a href="https://my.racknerd.com/cart.php?a=add&pid=1" class="order">ORDER NOW</a></td>
            </tr>
        </table>
        """
        block = BeautifulSoup(html, "html.parser").select_one("tr")

        product = _build_product(block, SITE, "https://www.racknerd.com/kvm-vps")

        self.assertEqual(product["name"], "512 MB KVM VPS")
        self.assertEqual(product["disk"], "30 GB RAID-10 SSD")
        self.assertEqual(product["cpu"], "1 vCore")

    def test_build_product_keeps_minimal_record_when_optional_fields_missing(self):
        html = """
        <section class="mystery-offer">
            <div>Storage VPS Special</div>
            <div>Only $14.00 /year</div>
            <a href="/cart.php?a=add&pid=303">Order Now</a>
        </section>
        """
        block = BeautifulSoup(html, "html.parser").select_one("section")

        product = _build_product(block, SITE, "https://www.racknerd.com/specials/")

        self.assertEqual(product["name"], "Storage VPS Special")
        self.assertEqual(product["price"], 14.0)
        self.assertEqual(product["disk"], "")
        self.assertEqual(product["availability_status"], "in_stock")

    def test_build_product_detects_sold_out_state(self):
        html = """
        <div class="package-box">
            <h3>4 GB KVM VPS</h3>
            <div class="price">$29.99 /year</div>
            <button disabled data-href="/cart.php?a=add&pid=404">Sold Out</button>
        </div>
        """
        block = BeautifulSoup(html, "html.parser").select_one(".package-box")

        product = _build_product(block, SITE, "https://www.racknerd.com/specials/")

        self.assertEqual(product["availability_status"], "out_of_stock")
        self.assertEqual(product["link"], "https://www.racknerd.com/cart.php?a=add&pid=404")

    def test_deduplicate_products_prefers_more_complete_record(self):
        products = [
            {
                "name": "1 GB KVM VPS",
                "price": 10.99,
                "link": "https://www.racknerd.com/cart.php?a=add&pid=101",
                "cpu": "",
                "ram": "",
                "disk": "",
                "bandwidth": "",
                "location": "",
                "availability_status": "unknown",
            },
            {
                "name": "1 GB KVM VPS",
                "price": 10.99,
                "link": "https://www.racknerd.com/cart.php?a=add&pid=101",
                "cpu": "1 vCPU Core",
                "ram": "1 GB RAM",
                "disk": "17 GB NVMe SSD",
                "bandwidth": "",
                "location": "",
                "availability_status": "in_stock",
            },
        ]

        deduplicated = _deduplicate_products(products)

        self.assertEqual(len(deduplicated), 1)
        self.assertEqual(deduplicated[0]["cpu"], "1 vCPU Core")


if __name__ == "__main__":
    unittest.main()
