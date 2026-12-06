"""Marketplace search data (FR-2): size and location on every listing.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from tests.test_marketplace_detail_favorites import MarketplaceTestBase


class ListingSearchDataTests(MarketplaceTestBase):
    def test_listings_carry_size_centre_and_boundary(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        rows = self.client.get("/api/listings").get_json()
        row = next(r for r in rows if r["id"] == listing_id)
        self.assertGreater(row["area_m2"], 0)
        self.assertAlmostEqual(row["center"]["lat"], -13.9, delta=0.05)
        self.assertGreaterEqual(len(row["boundary"]), 3)
        self.assertEqual(row["district"], self.district)
        self.assertFalse(row["under_offer"])
