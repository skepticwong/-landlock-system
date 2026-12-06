"""LandLock Estimate, nearby sales and listing stats on the public plot page.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from datetime import datetime, timedelta

from db.sqlite_db import db
from tests.test_marketplace_detail_favorites import MarketplaceTestBase, square


class EstimateTests(MarketplaceTestBase):
    def _sold(self, price, ta="TA One", village="Village", days_ago=30, size_deg=0.001):
        plot_id = self._plot(ta=ta, village=village, points=square(-13.95, 33.75, size_deg))
        when = (datetime.now() - timedelta(days=days_ago)).isoformat()
        db.insert("transactions", {
            "user_id": self.seller["id"], "seller_id": self.seller["id"], "buyer_id": self.buyer["id"],
            "plot_id": plot_id, "transaction_type": "sale", "status": "completed", "amount": price,
            "created_at": when, "updated_at": when,
        })
        return plot_id

    def _page(self, plot_id):
        return self.client.get(f"/api/public/plots/{plot_id}").get_json()

    def test_no_estimate_without_enough_sales(self):
        plot_id = self._plot()
        self._listing(plot_id)
        self._sold(4000000)
        body = self._page(plot_id)
        self.assertIsNone(body["estimate"]["value"])
        self.assertEqual(body["estimate"]["reason"], "few_sales")
        self.assertEqual(len(body["nearby_sales"]), 1)

    def test_estimate_from_nearby_sales(self):
        for price in (4000000, 5000000, 6000000):
            self._sold(price)
        plot_id = self._plot()
        self._listing(plot_id, price=9000000)
        est = self._page(plot_id)["estimate"]
        self.assertEqual(est["basis"], "sales")
        self.assertEqual(est["confidence"], "medium")
        self.assertEqual(est["sales_used"], 3)
        self.assertTrue(4000000 <= est["value"] <= 6000000, est)
        self.assertLessEqual(est["low"], est["value"])
        self.assertGreaterEqual(est["high"], est["value"])

    def test_bigger_plot_is_worth_more(self):
        for price in (4000000, 5000000, 6000000):
            self._sold(price)
        small = self._plot(points=square(-13.9, 33.7, 0.001))
        big = self._plot(points=square(-13.9, 33.7, 0.002))  # four times the area
        self._listing(small)
        self._listing(big)
        self.assertGreater(self._page(big)["estimate"]["value"], 3 * self._page(small)["estimate"]["value"])

    def test_sales_in_other_districts_and_old_sales_are_ignored(self):
        for price in (4000000, 5000000):
            self._sold(price)
        self._sold(5000000, days_ago=365 * 4)  # too old
        plot_id = self._plot()
        self._listing(plot_id)
        self.district = "Elsewhere" + self.district
        for price in (4000000, 5000000, 6000000):
            self._sold(price)
        est = self._page(plot_id)["estimate"]
        self.assertIsNone(est["value"])
        self.assertEqual(est["sales_used"], 2)

    def test_asking_prices_fill_in_with_low_confidence(self):
        self._sold(5000000)
        for price in (4000000, 6000000):
            other = self._plot()
            self._listing(other, price=price)
        plot_id = self._plot()
        self._listing(plot_id)
        est = self._page(plot_id)["estimate"]
        self.assertEqual((est["basis"], est["confidence"]), ("sales_and_asking", "low"))

    def test_nearby_sales_have_no_names(self):
        self._sold(5000000)
        plot_id = self._plot()
        self._listing(plot_id)
        sale = self._page(plot_id)["nearby_sales"][0]
        self.assertEqual(set(sale), {"plot_id", "place", "area_m2", "price", "per_m2", "sold_at", "distance_m"})

    def test_price_drop_shows_in_stats_and_history(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id, price=5000000)
        changed = self.client.put(f"/api/listings/{listing_id}/price", json={"asking_price": 4500000},
                                  headers=self.seller["headers"])
        self.assertEqual(changed.status_code, 200, changed.get_json())
        body = self._page(plot_id)
        self.assertEqual(body["listing_stats"]["price_drops"], 1)
        self.assertEqual(body["listing_stats"]["dropped_by"], 500000)
        self.assertIn("price_changed", [e["type"] for e in body["price_history"]])
