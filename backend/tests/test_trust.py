"""Trust (FR-7): seller profiles, ratings, reported listings.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from datetime import datetime

from db.sqlite_db import db

from tests.test_leads import LeadTestBase


class TrustTestBase(LeadTestBase):
    def _admin(self):
        admin = self._user("admin")
        db.update("users", {"is_superuser": True, "admin_access": True}, eq={"id": admin["id"]})
        return admin

    def _completed_sale(self):
        now = datetime.now().isoformat()
        return db.insert("transactions", {
            "user_id": self.seller["id"], "seller_id": self.seller["id"], "buyer_id": self.buyer["id"],
            "plot_id": self.plot_id, "transaction_type": "sale", "amount": 4800000, "status": "completed",
            "created_at": now, "updated_at": now,
        })["id"]


class SellerProfileTests(TrustTestBase):
    def test_profile_shows_listings_and_no_private_details(self):
        body = self.client.get(f"/api/sellers/{self.seller['id']}").get_json()
        self.assertEqual(body["listings"][0]["listing_id"], self.listing_id)
        self.assertTrue(body["identity_verified"])
        self.assertIsNone(body["response_rate"])  # too few enquiries to say
        self.assertNotIn("phone", body)
        self.assertNotIn("email", body)

    def test_unknown_or_empty_profile_is_404(self):
        self.assertEqual(self.client.get("/api/sellers/999999").status_code, 404)
        self.assertEqual(self.client.get(f"/api/sellers/{self.buyer['id']}").status_code, 404)


class ReviewTests(TrustTestBase):
    def test_buyer_rates_once_after_completed_sale(self):
        tx_id = self._completed_sale()
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/review", json={"rating": 5},
                                          headers=self.seller["headers"]).status_code, 403)
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/review", json={"rating": 9},
                                          headers=self.buyer["headers"]).status_code, 400)
        response = self.client.post(f"/api/transactions/{tx_id}/review", json={"rating": 4, "text": " Honest seller "},
                                    headers=self.buyer["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(response.get_json()["seller_rating"], {"count": 1, "average": 4.0})
        again = self.client.post(f"/api/transactions/{tx_id}/review", json={"rating": 1}, headers=self.buyer["headers"])
        self.assertEqual(again.status_code, 409)
        profile = self.client.get(f"/api/sellers/{self.seller['id']}").get_json()
        self.assertEqual(profile["reviews"][0]["text"], "Honest seller")
        self.assertEqual(profile["sales_completed"], 1)
        page = self.client.get(f"/api/public/plots/{self.plot_id}").get_json()
        self.assertEqual(page["seller"]["rating"]["average"], 4.0)
        cards = self.client.get("/api/listings").get_json()
        self.assertEqual(next(c for c in cards if c["id"] == self.listing_id)["seller_rating"]["count"], 1)
        mine = self.client.get("/api/transactions/reviewable", headers=self.buyer["headers"]).get_json()
        self.assertEqual(mine[0]["my_rating"], 4)

    def test_cannot_rate_unfinished_sale(self):
        tx_id = self._completed_sale()
        db.update("transactions", {"status": "pending_buyer"}, eq={"id": tx_id})
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/review", json={"rating": 5},
                                          headers=self.buyer["headers"]).status_code, 400)


class ReportTests(TrustTestBase):
    def _report(self, who=None, **body):
        return self.client.post(f"/api/listings/{self.listing_id}/report", json={"reason": "scam", **body},
                                headers=(who or self.buyer)["headers"])

    def test_report_goes_to_admin_queue_once(self):
        admin = self._admin()
        self.assertEqual(self._report(who=self.seller).status_code, 400)  # own listing
        self.assertEqual(self._report(reason="nope").status_code, 400)
        self.assertEqual(self._report(reason="other").status_code, 400)  # needs details
        self.assertEqual(self._report().status_code, 201)
        self.assertEqual(self._report().status_code, 409)
        queue = self.client.get("/api/admin/reports", headers=admin["headers"]).get_json()
        self.assertEqual(queue["counts"]["open"], 1)
        self.assertEqual(queue["reports"][0]["reason"], "scam")
        self.assertIn("Listing reported", [n["title"] for n in self._notifications(admin)])
        self.assertEqual(self.client.get("/api/admin/reports", headers=self.buyer["headers"]).status_code, 403)

    def test_admin_takes_listing_down(self):
        admin = self._admin()
        report_id = self._report().get_json()["id"]
        other = self._user("buyer2")
        self.client.post(f"/api/listings/{self.listing_id}/report", json={"reason": "not_owner"}, headers=other["headers"])
        response = self.client.post(f"/api/admin/reports/{report_id}", json={"action": "remove_listing", "note": "Fake"},
                                    headers=admin["headers"])
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(db.select("land_listings", eq={"id": self.listing_id})[0]["status"], "removed")
        self.assertEqual(self.client.get("/api/admin/reports", headers=admin["headers"]).get_json()["counts"]["open"], 0)
        self.assertIn("Listing taken down", [n["title"] for n in self._notifications(self.seller)])
        self.assertEqual(self.client.post(f"/api/admin/reports/{report_id}", json={"action": "dismiss"},
                                          headers=admin["headers"]).status_code, 409)

    def test_dismiss_keeps_listing(self):
        admin = self._admin()
        report_id = self._report().get_json()["id"]
        self.client.post(f"/api/admin/reports/{report_id}", json={"action": "dismiss"}, headers=admin["headers"])
        self.assertEqual(db.select("land_listings", eq={"id": self.listing_id})[0]["status"], "active")
