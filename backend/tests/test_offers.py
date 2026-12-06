"""Offers on land for sale (FR-6).

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from datetime import datetime, timedelta

from db.sqlite_db import db
from routes.transactions import _complete_transaction
from utils import offers as O
from utils import settings

from tests.test_leads import LeadTestBase


class OfferTestBase(LeadTestBase):
    def _offer(self, amount=4500000, buyer=None, **extra):
        buyer = buyer or self.buyer
        return self.client.post(f"/api/listings/{self.listing_id}/offers",
                                json={"amount": amount, **extra}, headers=buyer["headers"])

    def _act(self, offer_id, action, who, **body):
        return self.client.post(f"/api/offers/{offer_id}/{action}", json=body, headers=who["headers"])

    def _listing_public(self):
        return self.client.get(f"/api/public/plots/{self.plot_id}").get_json()["listing"]


class OfferTests(OfferTestBase):
    def test_buyer_makes_offer_and_owner_is_told(self):
        response = self._offer(conditions="Pay in two parts", completion_date="2099-01-31")
        self.assertEqual(response.status_code, 201, response.get_json())
        offer = response.get_json()
        self.assertEqual(offer["status"], "pending")
        self.assertEqual(offer["waiting_on"], "seller")
        self.assertEqual(offer["events"][0]["action"], "offered")
        lead = self._lead(offer["interest_id"])
        self.assertEqual(lead["lead_status"], "offer")
        self.assertIn("New offer on your plot", [n["title"] for n in self._notifications(self.seller)])
        self.assertTrue(self._listing_public()["under_offer"])
        listings = self.client.get("/api/listings").get_json()
        self.assertTrue(next(l for l in listings if l["id"] == self.listing_id)["under_offer"])

    def test_offer_rules(self):
        self.assertEqual(self._offer(buyer=self.seller).status_code, 400)  # own listing
        self.assertEqual(self._offer(amount=0).status_code, 400)
        self.assertEqual(self._offer(completion_date="2000-01-01").status_code, 400)
        self.assertEqual(self._offer().status_code, 201)
        again = self._offer()
        self.assertEqual(again.status_code, 409)
        self.assertIn("offer_id", again.get_json())

    def test_daily_limit(self):
        settings.save({"max_offers_per_day": 1}, None)
        try:
            self.assertEqual(self._offer().status_code, 201)
            other_plot = self._plot()
            self.listing_id = self._listing(other_plot)
            self.assertEqual(self._offer().status_code, 429)
        finally:
            settings.reset("max_offers_per_day")

    def test_counter_then_buyer_accepts(self):
        offer = self._offer().get_json()
        self.assertEqual(self._act(offer["id"], "counter", self.buyer, amount=4800000).status_code, 409)
        countered = self._act(offer["id"], "counter", self.seller, amount=4800000, note="Final price").get_json()
        self.assertEqual(countered["status"], "countered")
        self.assertEqual(countered["waiting_on"], "buyer")
        # one counter at a time: the owner cannot counter again
        self.assertEqual(self._act(offer["id"], "counter", self.seller, amount=4700000).status_code, 409)
        accepted = self._act(offer["id"], "accept", self.buyer).get_json()
        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(accepted["agreed_amount"], 4800000)
        self.assertEqual([e["action"] for e in accepted["events"]], ["offered", "countered", "accepted"])
        prefill = self.client.get(f"/api/leads/{offer['interest_id']}/sale-prefill",
                                  headers=self.seller["headers"]).get_json()
        self.assertEqual(prefill["amount"], 4800000)

    def test_buyer_revises_after_counter(self):
        offer = self._offer().get_json()
        self._act(offer["id"], "counter", self.seller, amount=4900000)
        revised = self._act(offer["id"], "revise", self.buyer, amount=4700000).get_json()
        self.assertEqual(revised["status"], "pending")
        self.assertIsNone(revised["counter_amount"])
        self.assertEqual(revised["amount"], 4700000)

    def test_accepting_one_closes_the_others(self):
        other = self._user("buyer2")
        first = self._offer().get_json()
        second = self._offer(buyer=other, amount=4600000).get_json()
        self._act(second["id"], "accept", self.seller)
        self.assertEqual(O.get(first["id"])["status"], "declined")
        self.assertEqual(self._offer(buyer=self._user("buyer3")).status_code, 409)
        self.assertIn("Offer not taken", [n["title"] for n in self._notifications(self.buyer)])

    def test_decline_and_withdraw_free_the_listing(self):
        offer = self._offer().get_json()
        self._act(offer["id"], "decline", self.seller)
        self.assertFalse(self._listing_public()["under_offer"])
        self.assertEqual(self._lead(offer["interest_id"])["lead_status"], "contacted")
        second = self._offer().get_json()  # a closed offer does not block a new one
        self.assertEqual(self._act(second["id"], "withdraw", self.buyer).get_json()["status"], "withdrawn")
        self.assertFalse(self._listing_public()["under_offer"])

    def test_strangers_cannot_see_or_answer(self):
        offer = self._offer().get_json()
        stranger = self._user("stranger")
        self.assertEqual(self.client.get(f"/api/offers/{offer['id']}", headers=stranger["headers"]).status_code, 404)
        self.assertEqual(self._act(offer["id"], "accept", stranger).status_code, 404)

    def test_open_offers_expire(self):
        offer = self._offer().get_json()
        db.update("offers", {"expires_at": (datetime.now() - timedelta(minutes=1)).isoformat()}, eq={"id": offer["id"]})
        mine = self.client.get("/api/offers?role=buyer", headers=self.buyer["headers"]).get_json()
        self.assertEqual(mine[0]["status"], "expired")
        self.assertFalse(self._listing_public()["under_offer"])

    def test_lead_carries_the_offer_and_plot_page_shows_mine(self):
        offer = self._offer().get_json()
        leads = self.client.get("/api/leads", headers=self.seller["headers"]).get_json()["leads"]
        lead = next(l for l in leads if l["id"] == offer["interest_id"])
        self.assertEqual(lead["offers"][0]["id"], offer["id"])
        self.assertTrue(lead["offers"][0]["my_turn"])
        page = self.client.get(f"/api/public/plots/{self.plot_id}", headers=self.buyer["headers"]).get_json()
        self.assertEqual(page["viewer"]["offer"]["id"], offer["id"])


class OfferSaleTests(OfferTestBase):
    def setUp(self):
        super().setUp()
        self.chief = self._user("chief")
        self.witness = self._user("witness")
        db.insert("chief_areas", {"chief_id": self.chief["id"], "area_type": "district",
                                  "area_id": self.district, "area_name": self.district,
                                  "created_at": datetime.now().isoformat()})

    def test_accepted_offer_becomes_a_sale(self):
        offer = self._offer().get_json()
        self._act(offer["id"], "accept", self.seller)
        response = self.client.post("/api/transactions/sale", json={
            "plot_id": self.plot_id, "witness_phone": self.witness["phone"], "amount": 4500000,
            "interest_id": offer["interest_id"]}, headers=self.seller["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        tx_id = response.get_json()["transaction"]["id"]
        self.assertEqual(O.get(offer["id"])["transaction_id"], tx_id)
        # with a sale running, the owner can no longer cancel the offer
        self.assertEqual(self._act(offer["id"], "cancel", self.seller).status_code, 409)
        _complete_transaction(tx_id)
        self.assertEqual(O.get(offer["id"])["status"], "sold")
