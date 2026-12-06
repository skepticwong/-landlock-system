"""Home dashboard (GET /api/home). Runs against a throwaway SQLite file."""
from tests.test_leads import LeadTestBase


class HomeTests(LeadTestBase):
    def _home(self, who):
        response = self.client.get("/api/home", headers=who["headers"])
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_new_enquiry_needs_the_owner(self):
        self.assertEqual(self._home(self.seller)["needs_you"], [])
        self._contact()
        home = self._home(self.seller)
        self.assertEqual(home["needs_you"][0]["kind"], "enquiry")
        self.assertEqual(home["listings"][0]["new_enquiries"], 1)
        self.assertEqual(home["counts"]["listings_live"], 1)
        self.assertTrue(any(u["title"] for u in home["updates"]))

    def test_offer_puts_owner_first_and_buyer_sees_fresh_listing(self):
        buyer_home = self._home(self.buyer)
        self.assertIn(self.listing_id, [f["id"] for f in buyer_home["fresh"]])
        self.client.post(f"/api/listings/{self.listing_id}/offers", json={"amount": 4000000},
                         headers=self.buyer["headers"])
        needs = self._home(self.seller)["needs_you"]
        self.assertEqual(needs[0]["kind"], "offer")
        self.assertEqual(self._home(self.buyer)["counts"]["offers_open"], 1)
