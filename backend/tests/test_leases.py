"""Rentals phase 2: applications, leases (never two tenants), notice and
move-out, holds that run out, and waiting lists.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from datetime import date, datetime, timedelta

from db.sqlite_db import db

from tests.test_units import UnitTestBase


class LeaseTestBase(UnitTestBase):
    def setUp(self):
        super().setUp()
        self.unit = self._add({"label": "A1", "monthly_rent": 150000, "bedrooms": 2}).get_json()["created"][0]

    def post(self, path, who, body=None):
        return self.client.post(path, json=body or {}, headers=who["headers"])

    def apply(self, who, unit_id=None):
        response = self.post(f"/api/rentals/{unit_id or self.unit['id']}/apply", who, {"message": "Hi"})
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["application_id"]

    def unit_status(self, unit_id=None):
        return db.select("units", eq={"id": unit_id or self.unit["id"]})[0]["status"]

    def accept(self, app_id, **terms):
        body = {"monthly_rent": 150000, "deposit": 300000, "start_date": date.today().isoformat(), **terms}
        return self.post(f"/api/applications/{app_id}/accept", self.seller, body)


class ApplicationFlowTests(LeaseTestBase):
    def test_vacant_to_occupied_and_back(self):
        app_id = self.apply(self.buyer)
        other = self._user("other")
        other_app = self.apply(other)

        accepted = self.accept(app_id)
        self.assertEqual(accepted.status_code, 201, accepted.get_json())
        lease = accepted.get_json()
        self.assertEqual(lease["status"], "reserved")
        self.assertEqual(self.unit_status(), "reserved")
        # The other applicant is told the unit is taken, and it leaves the marketplace
        self.assertEqual(db.select("rental_applications", eq={"id": other_app})[0]["status"], "declined")
        self.assertNotIn(self.unit["id"], [r["id"] for r in self.client.get(
            f"/api/rentals?district={self.district}").get_json()])

        # Tenant confirms, landlord records the deposit: active
        confirmed = self.post(f"/api/leases/{lease['id']}/confirm", self.buyer).get_json()
        self.assertEqual(confirmed["status"], "reserved")
        active = self.post(f"/api/leases/{lease['id']}/deposit-received", self.seller).get_json()
        self.assertEqual(active["status"], "active")
        self.assertEqual(self.unit_status(), "occupied")

        # Tenant gives notice, landlord confirms move-out
        end = (date.today() + timedelta(days=10)).isoformat()
        notice = self.post(f"/api/leases/{lease['id']}/notice", self.buyer, {"end_date": end})
        self.assertEqual(notice.get_json()["status"], "notice", notice.get_json())
        self.assertEqual(self.unit_status(), "notice")
        ended = self.post(f"/api/leases/{lease['id']}/end", self.seller, {"note": "Keys returned"})
        self.assertEqual(ended.get_json()["status"], "ended")
        self.assertEqual(self.unit_status(), "vacant")

    def test_no_deposit_means_confirmation_activates(self):
        lease = self.accept(self.apply(self.buyer), deposit=0).get_json()
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/confirm", self.buyer).get_json()["status"], "active")

    def test_a_unit_never_has_two_tenants(self):
        app_id = self.apply(self.buyer)
        self.accept(app_id)
        other = self._user("other")
        # Not listed any more, so nobody else can apply...
        self.assertEqual(self.post(f"/api/rentals/{self.unit['id']}/apply", other).status_code, 404)
        # ...the landlord cannot put a second tenant in directly...
        direct = self.post(f"/api/units/{self.unit['id']}/leases", self.seller,
                           {"phone": other["phone"], "monthly_rent": 1})
        self.assertEqual(direct.status_code, 409, direct.get_json())
        # ...and the database refuses a second live lease outright
        lease = db.select("leases", eq={"unit_id": self.unit["id"]})[0]
        clone = {k: v for k, v in lease.items() if k != "id"}
        clone["tenant_id"] = other["id"]
        from routes.leases import _insert_lease
        self.assertIsNone(_insert_lease(clone))
        self.assertEqual(len(db.select("leases", eq={"unit_id": self.unit["id"]})), 1)

    def test_unit_state_is_locked_while_leased(self):
        self.accept(self.apply(self.buyer))
        refused = self.client.put(f"/api/units/{self.unit['id']}", json={"status": "vacant"},
                                  headers=self.seller["headers"])
        self.assertEqual(refused.status_code, 400)

    def test_landlord_notice_respects_notice_period(self):
        lease = self.accept(self.apply(self.buyer), deposit=0, notice_days=30).get_json()
        self.post(f"/api/leases/{lease['id']}/confirm", self.buyer)
        too_soon = (date.today() + timedelta(days=5)).isoformat()
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/notice", self.seller,
                                   {"end_date": too_soon}).status_code, 400)
        ok = (date.today() + timedelta(days=31)).isoformat()
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/notice", self.seller,
                                   {"end_date": ok}).status_code, 200)
        # The tenant cannot withdraw the landlord's notice; the landlord can
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/withdraw-notice", self.buyer).status_code, 403)
        back = self.post(f"/api/leases/{lease['id']}/withdraw-notice", self.seller).get_json()
        self.assertEqual(back["status"], "active")
        self.assertEqual(self.unit_status(), "occupied")

    def test_hold_runs_out(self):
        lease = self.accept(self.apply(self.buyer)).get_json()
        db.update("leases", {"hold_until": (datetime.now() - timedelta(minutes=1)).isoformat()},
                  eq={"id": lease["id"]})
        body = self.client.get(f"/api/leases/{lease['id']}", headers=self.buyer["headers"]).get_json()
        self.assertEqual(body["status"], "expired")
        self.assertEqual(self.unit_status(), "vacant")
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/confirm", self.buyer).status_code, 400)

    def test_cancel_reservation_frees_unit(self):
        lease = self.accept(self.apply(self.buyer)).get_json()
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/cancel", self.buyer).get_json()["status"], "cancelled")
        self.assertEqual(self.unit_status(), "vacant")

    def test_permissions(self):
        app_id = self.apply(self.buyer)
        stranger = self._user("stranger")
        self.assertEqual(self.accept_as(stranger, app_id).status_code, 403)
        self.assertEqual(self.post(f"/api/applications/{app_id}/withdraw", stranger).status_code, 403)
        lease = self.accept(app_id).get_json()
        self.assertEqual(self.client.get(f"/api/leases/{lease['id']}",
                                         headers=stranger["headers"]).status_code, 403)
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/confirm", self.seller).status_code, 403)
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/deposit-received", self.buyer).status_code, 403)
        # Landlord sees the tenant's phone; the tenant sees who to contact once leased
        self.assertEqual(self.client.get(f"/api/leases/{lease['id']}", headers=self.seller["headers"])
                         .get_json()["tenant"]["phone"], self.buyer["phone"])

    def accept_as(self, who, app_id):
        return self.post(f"/api/applications/{app_id}/accept", who, {"monthly_rent": 1})

    def test_caretaker_can_run_leases(self):
        caretaker = self._user("caretaker")
        self.post(f"/api/buildings/{self.building_id}/managers", self.seller, {"phone": caretaker["phone"]})
        app_id = self.apply(self.buyer)
        response = self.post(f"/api/applications/{app_id}/accept", caretaker,
                             {"monthly_rent": 150000, "deposit": 0})
        self.assertEqual(response.status_code, 201, response.get_json())

    def test_add_existing_tenant_directly(self):
        self.client.put(f"/api/units/{self.unit['id']}", json={"status": "occupied"}, headers=self.seller["headers"])
        response = self.post(f"/api/units/{self.unit['id']}/leases", self.seller, {
            "phone": self.buyer["phone"], "monthly_rent": 140000, "deposit": 280000, "deposit_received": True,
            "start_date": "2026-01-01",
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        lease = response.get_json()
        self.assertEqual(lease["status"], "reserved")
        self.assertEqual(self.post(f"/api/leases/{lease['id']}/confirm", self.buyer).get_json()["status"], "active")
        mine = self.client.get("/api/my-rentals", headers=self.buyer["headers"]).get_json()
        self.assertEqual([l["id"] for l in mine["leases"]], [lease["id"]])
        self.assertTrue(mine["leases"][0]["contacts"])

    def test_bad_terms_refused(self):
        app_id = self.apply(self.buyer)
        self.assertEqual(self.accept(app_id, due_day=31).status_code, 400)
        self.assertEqual(self.accept(app_id, start_date="tomorrow").status_code, 400)
        self.assertEqual(self.accept(app_id, monthly_rent=0).status_code, 400)


class WaitingListTests(LeaseTestBase):
    def setUp(self):
        super().setUp()
        # The building is full: A1 is let
        lease = self.accept(self.apply(self.buyer), deposit=0).get_json()
        self.post(f"/api/leases/{lease['id']}/confirm", self.buyer)
        self.lease_id = lease["id"]
        self.assertEqual(self.client.put(f"/api/buildings/{self.building_id}/waitlist", json={"enabled": True},
                                         headers=self.seller["headers"]).status_code, 200)
        self.first, self.second = self._user("first"), self._user("second")
        for who in (self.first, self.second):
            joined = self.post(f"/api/buildings/{self.building_id}/waitlist/join", who, {"unit_type": "flat"})
            self.assertEqual(joined.status_code, 201, joined.get_json())

    def _entry(self, who):
        return self.client.get("/api/my-rentals", headers=who["headers"]).get_json()["waitlist"]

    def _free_a1(self):
        self.post(f"/api/leases/{self.lease_id}/end", self.seller)

    def test_queue_positions_and_public_listing(self):
        self.assertEqual(self._entry(self.second)[0]["position"], 2)
        listed = [w for w in self.client.get("/api/waitlists").get_json() if w["id"] == self.building_id]
        self.assertEqual(listed[0]["waiting"], 2)

    def test_freed_unit_goes_to_first_in_line(self):
        self._free_a1()
        self.assertEqual(self.unit_status(), "reserved")  # held for the offer, off the marketplace
        entry = self._entry(self.first)[0]
        self.assertEqual(entry["status"], "offered")
        self.assertEqual(entry["offered_unit"]["label"], "A1")

        accepted = self.post(f"/api/waitlist/{entry['id']}/accept", self.first)
        self.assertEqual(accepted.status_code, 201, accepted.get_json())
        lease = self.accept(accepted.get_json()["application_id"], deposit=0)
        self.assertEqual(lease.status_code, 201, lease.get_json())

    def test_declined_or_expired_offer_moves_down_the_line(self):
        self._free_a1()
        entry = self._entry(self.first)[0]
        self.post(f"/api/waitlist/{entry['id']}/decline", self.first)
        self.assertEqual(self._entry(self.second)[0]["status"], "offered")

        second_entry = self._entry(self.second)[0]
        db.update("waitlist_entries", {"offer_expires_at": (datetime.now() - timedelta(minutes=1)).isoformat()},
                  eq={"id": second_entry["id"]})
        self.assertEqual(self._entry(self.second), [])  # expired, off the list
        self.assertEqual(self.unit_status(), "vacant")  # nobody left in line

    def test_others_cannot_take_an_offered_unit(self):
        self._free_a1()
        other = self._user("other")
        direct = self.post(f"/api/units/{self.unit['id']}/leases", self.seller,
                           {"phone": other["phone"], "monthly_rent": 1})
        self.assertEqual(direct.status_code, 409, direct.get_json())
