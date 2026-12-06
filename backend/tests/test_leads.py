"""Tests for the buyer lead flow: contact form, site visits, seller inbox,
sales linked to leads, saved searches with alerts, and price drops.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
import json
import unittest
from datetime import datetime, timedelta
from unittest import mock

from db import sqlite_db
from db.sqlite_db import db
from routes.transactions import _complete_transaction
from utils import leads as L

from tests.test_marketplace_detail_favorites import MarketplaceTestBase


def future(hours):
    return (datetime.now() + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


class LeadTestBase(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.plot_id = self._plot()
        self.listing_id = self._listing(self.plot_id)

    def _contact(self, buyer=None, **extra):
        buyer = buyer or self.buyer
        body = {"contact_name": "Chikondi", "contact_phone": buyer["phone"],
                "contact_email": "chikondi@example.com", "message": "Is it still available?", **extra}
        return self.client.post(f"/api/listings/{self.listing_id}/interest", json=body, headers=buyer["headers"])

    def _notifications(self, user):
        return db.select("notifications", eq={"user_id": user["id"]}, order="id ASC")

    def _lead(self, interest_id):
        return db.select("buyer_interests", eq={"id": interest_id})[0]


class ContactFormTests(LeadTestBase):
    def test_contact_form_creates_new_lead_and_notifies_owner(self):
        with mock.patch("utils.leads.send_sms") as sms:
            response = self._contact()
        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()
        self.assertEqual(body["lead_status"], "new")
        self.assertEqual(body["status"], "pending_consent")
        self.assertEqual(body["sellerPhone"], "")  # owner phone stays private
        row = self._lead(body["id"])
        self.assertEqual(row["contact_name"], "Chikondi")
        self.assertEqual(row["contact_email"], "chikondi@example.com")
        notes = self._notifications(self.seller)
        self.assertEqual(notes[-1]["type"], "interest")
        self.assertTrue(notes[-1]["link"].startswith("/leads"))
        sms.assert_called_once()
        self.assertEqual(sms.call_args[0][0], self.seller["phone"])

    def test_contact_form_prefills_from_profile(self):
        response = self.client.post(f"/api/listings/{self.listing_id}/interest", json={},
                                    headers=self.buyer["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        row = self._lead(response.get_json()["id"])
        self.assertEqual(row["contact_name"], "buyer")
        self.assertEqual(row["contact_phone"], self.buyer["phone"])
        self.assertTrue(row["message"])

    def test_validation_and_duplicates(self):
        bad = self._contact(contact_email="not-an-email")
        self.assertEqual(bad.status_code, 400)
        bad = self._contact(contact_phone="12")
        self.assertEqual(bad.status_code, 400)
        own = self.client.post(f"/api/listings/{self.listing_id}/interest", json={},
                               headers=self.seller["headers"])
        self.assertEqual(own.status_code, 400)
        first = self._contact()
        self.assertEqual(first.status_code, 201)
        again = self._contact()
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.get_json()["interest_id"], first.get_json()["id"])

    def test_contact_with_visit_slots(self):
        response = self._contact(wants_visit=True, visit_slots=[future(48), future(72), future(48)])
        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()
        self.assertTrue(body["wants_visit"])
        self.assertEqual(body["open_visit"]["status"], "requested")
        self.assertEqual(len(body["open_visit"]["proposed_slots"]), 2)  # duplicate removed
        types = [n["type"] for n in self._notifications(self.seller)]
        self.assertIn("visit", types)

    def test_visit_slots_must_be_future_and_at_most_three(self):
        past = self._contact(wants_visit=True, visit_slots=[(datetime.now() - timedelta(hours=1)).isoformat()])
        self.assertEqual(past.status_code, 400)
        many = self._contact(wants_visit=True, visit_slots=[future(h) for h in (24, 48, 72, 96)])
        self.assertEqual(many.status_code, 400)
        self.assertFalse(db.select("buyer_interests", eq={"listing_id": self.listing_id}))

    def test_plot_contact_state_includes_lead_and_visit(self):
        self._contact(wants_visit=True, visit_slots=[future(30)])
        body = self.client.get(f"/api/plots/{self.plot_id}/contact", headers=self.buyer["headers"]).get_json()
        self.assertEqual(body["state"], "pending_consent")
        self.assertEqual(body["lead_status"], "new")
        self.assertEqual(body["open_visit"]["status"], "requested")
        self.assertNotIn("seller_phone", body)


class OwnerAcceptAndChatTests(LeadTestBase):
    def test_accept_shares_phone_seeds_chat_and_moves_to_contacted(self):
        interest_id = self._contact().get_json()["id"]
        blocked = self.client.get(f"/api/interests/{interest_id}/messages", headers=self.buyer["headers"])
        self.assertEqual(blocked.status_code, 403)

        response = self.client.post(f"/api/interests/{interest_id}/approve", headers=self.seller["headers"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._lead(interest_id)["lead_status"], "contacted")

        mine = self.client.get("/api/interests/my", headers=self.buyer["headers"]).get_json()
        self.assertEqual(mine[0]["sellerPhone"], self.seller["phone"])
        contact = self.client.get(f"/api/plots/{self.plot_id}/contact", headers=self.buyer["headers"]).get_json()
        self.assertEqual(contact["seller_phone"], self.seller["phone"])

        chat = self.client.get(f"/api/interests/{interest_id}/messages", headers=self.seller["headers"]).get_json()
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]["message"], "Is it still available?")
        sent = self.client.post(f"/api/interests/{interest_id}/messages", json={"message": "Yes it is"},
                                headers=self.seller["headers"])
        self.assertEqual(sent.status_code, 201)
        empty = self.client.post(f"/api/interests/{interest_id}/messages", json={"message": "  "},
                                 headers=self.buyer["headers"])
        self.assertEqual(empty.status_code, 400)
        # The inbox shows the newest message as each side sees it.
        seller_view = self.client.get("/api/leads", headers=self.seller["headers"]).get_json()["leads"][0]
        self.assertEqual(seller_view["last_message"]["text"], "Yes it is")
        self.assertTrue(seller_view["last_message"]["is_mine"])
        buyer_view = self.client.get("/api/interests/my", headers=self.buyer["headers"]).get_json()[0]
        self.assertFalse(buyer_view["last_message"]["is_mine"])
        self.assertTrue(buyer_view["sellerIdentityVerified"])
        self.assertTrue(seller_view["buyerIdentityVerified"])

    def test_only_the_seller_can_accept_or_move_a_lead(self):
        interest_id = self._contact().get_json()["id"]
        stranger = self._user("stranger")
        for user in (self.buyer, stranger):
            r = self.client.post(f"/api/interests/{interest_id}/approve", headers=user["headers"])
            self.assertEqual(r.status_code, 403)
            r = self.client.put(f"/api/leads/{interest_id}/status", json={"lead_status": "offer"},
                                headers=user["headers"])
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self._lead(interest_id)["status"], "pending_consent")

    def test_reject_closes_lead(self):
        interest_id = self._contact(wants_visit=True, visit_slots=[future(30)]).get_json()["id"]
        self.client.post(f"/api/interests/{interest_id}/reject", headers=self.seller["headers"])
        row = self._lead(interest_id)
        self.assertEqual(row["status"], "rejected")
        self.assertEqual(row["lead_status"], "closed")
        self.assertEqual(L.visits_for(interest_id)[0]["status"], "cancelled")
        mine = self.client.get("/api/interests/my", headers=self.buyer["headers"]).get_json()
        self.assertEqual(mine[0]["sellerPhone"], "")


class InboxTests(LeadTestBase):
    def test_inbox_lists_leads_with_counts_and_filters(self):
        first = self._contact().get_json()["id"]
        other = self._user("buyer2")
        self._contact(buyer=other)
        r = self.client.put(f"/api/leads/{first}/status", json={"lead_status": "offer", "seller_note": "Offered 4.5m"},
                            headers=self.seller["headers"])
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["seller_note"], "Offered 4.5m")
        body = self.client.get("/api/leads", headers=self.seller["headers"]).get_json()
        self.assertEqual(body["counts"]["offer"], 1)
        self.assertEqual(body["counts"]["new"], 1)
        self.assertEqual([s["value"] for s in body["statuses"]],
                         ["new", "contacted", "visit_booked", "offer", "sold", "closed"])
        offers = self.client.get("/api/leads?status=offer", headers=self.seller["headers"]).get_json()
        self.assertEqual([lead["id"] for lead in offers["leads"]], [first])
        # Buyer contact details are visible to the seller (the buyer sent them).
        self.assertEqual(offers["leads"][0]["buyerEmail"], "chikondi@example.com")
        bad = self.client.put(f"/api/leads/{first}/status", json={"lead_status": "maybe"},
                              headers=self.seller["headers"])
        self.assertEqual(bad.status_code, 400)
        # Old list endpoint still works for the Transactions page.
        old = self.client.get("/api/interests", headers=self.seller["headers"]).get_json()
        self.assertEqual(len(old), 2)
        self.assertIn("buyerName", old[0])

    def test_old_statuses_are_migrated(self):
        conn = sqlite_db.get_db_connection()
        now = datetime.now().isoformat()
        ids = []
        for status in ("pending_consent", "contact_shared", "rejected"):
            cur = conn.execute(
                "INSERT INTO buyer_interests (listing_id, buyer_id, seller_id, message, status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'old', ?, ?, ?)",
                (self.listing_id, self.buyer["id"], self.seller["id"], status, now, now),
            )
            ids.append(cur.lastrowid)
        conn.commit()
        conn.close()
        sqlite_db.init_db()
        self.assertEqual([self._lead(i)["lead_status"] for i in ids], ["new", "contacted", "closed"])


class VisitTests(LeadTestBase):
    def setUp(self):
        super().setUp()
        self.interest_id = self._contact().get_json()["id"]

    def _request(self, slots, user=None):
        return self.client.post(f"/api/interests/{self.interest_id}/visits",
                                json={"slots": slots, "note": "Morning is best"},
                                headers=(user or self.buyer)["headers"])

    def test_confirm_books_visit_shares_contact_and_notifies_buyer(self):
        slots = [future(72), future(96)]
        visit = self._request(slots).get_json()
        wrong = self.client.post(f"/api/visits/{visit['id']}/confirm", json={"slot": future(120)},
                                 headers=self.seller["headers"])
        self.assertEqual(wrong.status_code, 400)
        not_owner = self.client.post(f"/api/visits/{visit['id']}/confirm", json={"slot": slots[0]},
                                     headers=self.buyer["headers"])
        self.assertEqual(not_owner.status_code, 403)
        ok = self.client.post(f"/api/visits/{visit['id']}/confirm", json={"slot": slots[1]},
                              headers=self.seller["headers"])
        self.assertEqual(ok.status_code, 200, ok.get_json())
        self.assertEqual(ok.get_json()["confirmed_slot"], slots[1])
        row = self._lead(self.interest_id)
        self.assertEqual(row["lead_status"], "visit_booked")
        self.assertEqual(row["status"], "contact_shared")
        titles = [n["title"] for n in self._notifications(self.buyer)]
        self.assertIn("Site visit confirmed", titles)

    def test_new_request_replaces_open_one_and_decline_asks_for_new_times(self):
        first = self._request([future(50)]).get_json()
        second = self._request([future(60), future(70)]).get_json()
        visits = {v["id"]: v["status"] for v in L.visits_for(self.interest_id)}
        self.assertEqual(visits[first["id"]], "cancelled")
        self.assertEqual(visits[second["id"]], "requested")
        declined = self.client.post(f"/api/visits/{second['id']}/decline", json={"note": "Away that week"},
                                    headers=self.seller["headers"])
        self.assertEqual(declined.get_json()["status"], "declined")
        self.assertIn("Please suggest other visit times", [n["title"] for n in self._notifications(self.buyer)])

    def test_cancel_moves_booked_lead_back_to_contacted(self):
        visit = self._request([future(50)]).get_json()
        self.client.post(f"/api/visits/{visit['id']}/confirm", json={"slot": visit["proposed_slots"][0]},
                         headers=self.seller["headers"])
        r = self.client.post(f"/api/visits/{visit['id']}/cancel", headers=self.buyer["headers"])
        self.assertEqual(r.get_json()["status"], "cancelled")
        self.assertEqual(self._lead(self.interest_id)["lead_status"], "contacted")
        self.assertIn("Site visit cancelled", [n["title"] for n in self._notifications(self.seller)])

    def test_reminders_sent_once_for_visits_within_a_day(self):
        soon = self._request([future(5)]).get_json()
        with mock.patch("utils.leads.send_sms") as sms:
            self.client.post(f"/api/visits/{soon['id']}/confirm", json={"slot": soon["proposed_slots"][0]},
                             headers=self.seller["headers"])
            # Confirming runs the reminder sweep straight away.
            self.assertTrue(db.select("visit_requests", eq={"id": soon["id"]})[0]["reminder_sent_at"])
            reminded = [c for c in sms.call_args_list if "reminder" in c[0][1]]
            self.assertEqual(len(reminded), 2)  # buyer and owner
        self.assertEqual(L.send_due_visit_reminders(), 0)
        for user in (self.buyer, self.seller):
            self.assertIn("Site visit reminder", [n["title"] for n in self._notifications(user)])

    def test_far_visit_is_reminded_later(self):
        far = self._request([future(72)]).get_json()
        self.client.post(f"/api/visits/{far['id']}/confirm", json={"slot": far["proposed_slots"][0]},
                         headers=self.seller["headers"])
        self.assertEqual(L.send_due_visit_reminders(), 0)
        self.assertEqual(L.send_due_visit_reminders(now=datetime.now() + timedelta(hours=60)), 1)


class SaleFromLeadTests(LeadTestBase):
    def setUp(self):
        super().setUp()
        self.chief = self._user("chief")
        self.witness = self._user("witness")
        db.insert("chief_areas", {"chief_id": self.chief["id"], "area_type": "district",
                                  "area_id": self.district, "area_name": self.district,
                                  "created_at": datetime.now().isoformat()})
        self.interest_id = self._contact().get_json()["id"]
        self.client.post(f"/api/interests/{self.interest_id}/approve", headers=self.seller["headers"])

    def _start_sale(self, **extra):
        body = {"plot_id": self.plot_id, "witness_phone": self.witness["phone"], "amount": 4800000,
                "interest_id": self.interest_id, **extra}
        return self.client.post("/api/transactions/sale", json=body, headers=self.seller["headers"])

    def test_prefill_returns_plot_buyer_and_price(self):
        body = self.client.get(f"/api/leads/{self.interest_id}/sale-prefill",
                               headers=self.seller["headers"]).get_json()
        self.assertEqual(body["plot_id"], self.plot_id)
        self.assertEqual(body["parcel_id"], f"MLW-{self.plot_id}")
        self.assertEqual(body["buyer_phone"], self.buyer["phone"])
        self.assertEqual(body["amount"], 5000000)
        denied = self.client.get(f"/api/leads/{self.interest_id}/sale-prefill", headers=self.buyer["headers"])
        self.assertEqual(denied.status_code, 403)

    def test_start_sale_links_lead_and_completion_marks_sold_and_closes_others(self):
        other = self._user("buyer2")
        other_id = self._contact(buyer=other).get_json()["id"]

        wrong_phone = self._start_sale(buyer_phone=other["phone"])
        self.assertEqual(wrong_phone.status_code, 400)

        response = self._start_sale()  # no buyer_phone needed
        self.assertEqual(response.status_code, 201, response.get_json())
        tx_id = response.get_json()["transaction"]["id"]
        lead = self._lead(self.interest_id)
        self.assertEqual(lead["lead_status"], "offer")
        self.assertEqual(lead["transaction_id"], tx_id)
        self.assertEqual(db.select("transactions", eq={"id": tx_id})[0]["interest_id"], self.interest_id)

        _complete_transaction(tx_id)
        self.assertEqual(self._lead(self.interest_id)["lead_status"], "sold")
        self.assertEqual(self._lead(other_id)["lead_status"], "closed")
        self.assertIn("Plot no longer available", [n["title"] for n in self._notifications(other)])

    def test_rejected_sale_returns_lead_to_contacted(self):
        tx_id = self._start_sale().get_json()["transaction"]["id"]
        self.client.post(f"/api/transactions/{tx_id}/reject", json={"reason": "changed mind"},
                         headers=self.buyer["headers"])
        self.assertEqual(self._lead(self.interest_id)["lead_status"], "contacted")

    def test_sale_without_lead_still_needs_buyer_phone(self):
        r = self.client.post("/api/transactions/sale", json={
            "plot_id": self.plot_id, "witness_phone": self.witness["phone"]}, headers=self.seller["headers"])
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/transactions/sale", json={
            "plot_id": self.plot_id, "witness_phone": self.witness["phone"], "buyer_phone": self.buyer["phone"],
            "amount": 1000}, headers=self.seller["headers"])
        self.assertEqual(r.status_code, 201, r.get_json())


class SavedSearchTests(MarketplaceTestBase):
    def _search(self, user=None, **filters):
        return self.client.post("/api/saved-searches", json={
            "filters": {"district": self.district, **filters}, "alert_sms": True,
        }, headers=(user or self.buyer)["headers"])

    def _alerts(self, user):
        return [n for n in db.select("notifications", eq={"user_id": user["id"]}) if n["type"] == "search_alert"]

    def test_create_list_update_delete(self):
        existing = self._listing(self._plot(), price=3000000)
        created = self._search(max_price=4000000, listing_type="sale")
        self.assertEqual(created.status_code, 201, created.get_json())
        body = created.get_json()
        self.assertEqual(body["match_count"], 1)
        self.assertIn(self.district, body["name"])
        dup = self._search(max_price=4000000, listing_type="sale")
        self.assertEqual(dup.status_code, 409)
        matches = self.client.get(f"/api/saved-searches/{body['id']}/matches",
                                  headers=self.buyer["headers"]).get_json()
        self.assertEqual([m["listing_id"] for m in matches["results"]], [existing])
        updated = self.client.put(f"/api/saved-searches/{body['id']}", json={"name": "Cheap", "alert_sms": False},
                                  headers=self.buyer["headers"]).get_json()
        self.assertEqual(updated["name"], "Cheap")
        self.assertFalse(updated["alert_sms"])
        other = self._user("other")
        self.assertEqual(self.client.delete(f"/api/saved-searches/{body['id']}",
                                            headers=other["headers"]).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/saved-searches/{body['id']}",
                                            headers=self.buyer["headers"]).status_code, 200)
        self.assertEqual(self.client.get("/api/saved-searches", headers=self.buyer["headers"]).get_json(), [])

    def test_bad_filters_rejected(self):
        self.assertEqual(self._search(min_price=10, max_price=5).status_code, 400)
        self.assertEqual(self._search(listing_type="swap").status_code, 400)
        self.assertEqual(self._search(min_price="abc").status_code, 400)

    def test_new_matching_listing_alerts_once_in_app_and_sms(self):
        self._search(max_price=6000000)
        with mock.patch("utils.leads.send_sms") as sms:
            self._listing(self._plot(), price=5000000)          # matches
            self._listing(self._plot(), price=9000000)          # too expensive
            owner2 = self._user("o2")
            self._listing(self._plot(owner=owner2, ta="TA Two"), owner=owner2, price=100)
        alerts = self._alerts(self.buyer)
        self.assertEqual(len(alerts), 2)
        self.assertTrue(all(a["title"] == "New listing for your saved search" for a in alerts))
        self.assertEqual(sms.call_count, 2)
        # The seller's own listing never alerts the seller.
        self._search(user=self.seller)
        self._listing(self._plot(), price=1)
        self.assertEqual(self._alerts(self.seller), [])

    def test_price_drop_alerts_saved_searches_and_favorites(self):
        listing_id = self._listing(self._plot(), price=8000000)
        self._search(max_price=6000000)
        fan = self._user("fan")
        self.client.put(f"/api/favorites/{listing_id}", headers=fan["headers"])

        up = self.client.put(f"/api/listings/{listing_id}/price", json={"asking_price": 9000000},
                             headers=self.seller["headers"])
        self.assertFalse(up.get_json()["price_drop"])
        self.assertEqual(self._alerts(self.buyer), [])

        denied = self.client.put(f"/api/listings/{listing_id}/price", json={"asking_price": 1},
                                 headers=self.buyer["headers"])
        self.assertEqual(denied.status_code, 403)

        down = self.client.put(f"/api/listings/{listing_id}/price", json={"asking_price": 5500000},
                               headers=self.seller["headers"])
        self.assertTrue(down.get_json()["price_drop"])
        alerts = self._alerts(self.buyer)
        self.assertEqual(len(alerts), 1)
        self.assertIn("dropped", alerts[0]["message"])
        self.assertEqual(len(self._alerts(fan)), 1)
        changes = db.select("listing_price_changes", eq={"listing_id": listing_id})
        self.assertEqual(len(changes), 2)

    def test_saved_filters_round_trip(self):
        created = self._search(query="road", min_area_m2=100).get_json()
        row = db.select("saved_searches", eq={"id": created["id"]})[0]
        self.assertEqual(json.loads(row["filters"])["query"], "road")
        self.assertEqual(created["filters"]["min_area_m2"], 100)


if __name__ == "__main__":
    unittest.main()
