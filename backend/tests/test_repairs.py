"""Tenant repair requests: report, landlord sees and books a visit, marks it
fixed, tenant confirms or reopens, and unanswered fixes close after 7 days.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from datetime import datetime, timedelta

from db.sqlite_db import db

from tests.test_leases import LeaseTestBase


class RepairTestBase(LeaseTestBase):
    def setUp(self):
        super().setUp()
        lease = self.accept(self.apply(self.buyer), deposit=0).get_json()
        self.post(f"/api/leases/{lease['id']}/confirm", self.buyer)
        self.lease = db.select("leases", eq={"id": lease["id"]})[0]
        self.assertEqual(self.lease["status"], "active")

    def report(self, who=None, **body):
        data = {"category": "plumbing", "urgency": "soon", "title": "Kitchen tap leaks", **body}
        return self.post(f"/api/leases/{self.lease['id']}/repairs", who or self.buyer, data)

    def notes(self, user):
        return db.select("notifications", eq={"user_id": user["id"], "type": "repair"})

    def get(self, path, who):
        return self.client.get(path, headers=who["headers"])


class ReportTests(RepairTestBase):
    def test_only_tenant_on_live_lease(self):
        self.assertEqual(self.report(self.seller).status_code, 403)
        self.assertEqual(self.report(self._user("stranger")).status_code, 403)
        self.assertEqual(self.report(category="nonsense").status_code, 400)
        self.assertEqual(self.report(title="").status_code, 400)
        db.update("leases", {"status": "ended"}, eq={"id": self.lease["id"]})
        self.assertEqual(self.report().status_code, 400)

    def test_emergency_reaches_landlord(self):
        r = self.report(urgency="emergency", category="electricity", title="Sparks from socket")
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["status"], "reported")
        titles = [n["title"] for n in self.notes(self.seller)]
        self.assertIn("Emergency repair reported", titles)

    def test_strangers_cannot_see(self):
        rid = self.report().get_json()["id"]
        self.assertEqual(self.get(f"/api/repairs/{rid}", self._user("nosy")).status_code, 404)
        self.assertEqual(self.post(f"/api/repairs/{rid}/messages", self._user("nosy2"), {"text": "hi"}).status_code, 404)


class FlowTests(RepairTestBase):
    def test_seen_scheduled_fixed_confirmed(self):
        rid = self.report().get_json()["id"]
        # Landlord opening it marks it seen and tells the tenant
        seen = self.get(f"/api/repairs/{rid}", self.seller).get_json()
        self.assertEqual(seen["status"], "seen")
        self.assertIn("Your landlord saw your repair request", [n["title"] for n in self.notes(self.buyer)])
        # Tenant cannot book or fix
        self.assertEqual(self.post(f"/api/repairs/{rid}/fixed", self.buyer).status_code, 403)
        visit = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0).isoformat(timespec="minutes")
        booked = self.post(f"/api/repairs/{rid}/schedule", self.seller, {"visit_at": visit, "note": "Plumber Banda"})
        self.assertEqual(booked.get_json()["status"], "scheduled", booked.get_json())
        # Can't confirm before it is fixed
        self.assertEqual(self.post(f"/api/repairs/{rid}/confirm", self.buyer).status_code, 409)
        fixed = self.post(f"/api/repairs/{rid}/fixed", self.seller, {"note": "New washer"}).get_json()
        self.assertEqual(fixed["status"], "fixed")
        self.assertIn("auto_close_at", fixed)
        mine = self.get("/api/repairs/mine", self.buyer).get_json()
        self.assertTrue(mine[0]["my_turn"])
        done = self.post(f"/api/repairs/{rid}/confirm", self.buyer).get_json()
        self.assertEqual((done["status"], done["closed_how"]), ("closed", "confirmed"))
        kinds = [e["kind"] for e in done["events"]]
        self.assertEqual(kinds, ["reported", "seen", "scheduled", "fixed", "confirmed"])

    def test_reopen_needs_reason(self):
        rid = self.report().get_json()["id"]
        self.post(f"/api/repairs/{rid}/fixed", self.seller)
        self.assertEqual(self.post(f"/api/repairs/{rid}/reopen", self.buyer).status_code, 400)
        again = self.post(f"/api/repairs/{rid}/reopen", self.buyer, {"note": "Still dripping"}).get_json()
        self.assertEqual((again["status"], again["reopened"]), ("reported", 1))
        self.assertIn("Repair reopened", [n["title"] for n in self.notes(self.seller)])

    def test_auto_close_after_seven_days(self):
        rid = self.report().get_json()["id"]
        self.post(f"/api/repairs/{rid}/fixed", self.seller)
        old = (datetime.now() - timedelta(days=8)).isoformat(timespec="seconds")
        db.update("repair_requests", {"fixed_at": old}, eq={"id": rid})
        r = self.get(f"/api/repairs/{rid}", self.buyer).get_json()
        self.assertEqual((r["status"], r["closed_how"]), ("closed", "auto"))
        # Tenant can still reopen an auto-closed one
        self.assertEqual(self.post(f"/api/repairs/{rid}/reopen", self.buyer, {"note": "No"}).get_json()["status"],
                         "reported")

    def test_building_list_and_home(self):
        self.report(urgency="emergency", title="No water")
        rid = self.report(title="Door lock").get_json()["id"]
        body = self.get(f"/api/buildings/{self.unit['structure_id']}/repairs", self.seller).get_json()
        self.assertEqual(body["counts"]["open"], 2)
        self.assertEqual(body["repairs"][0]["title"], "No water")
        self.assertEqual(self.get(f"/api/buildings/{self.unit['structure_id']}/repairs", self.buyer).status_code, 404)
        home = self.get("/api/home", self.seller).get_json()
        repairs = [i for i in home["needs_you"] if i["kind"] == "repair"]
        self.assertEqual(len(repairs), 2)
        self.assertTrue(home["needs_you"][0]["urgent"])
        # withdraw
        self.assertEqual(self.post(f"/api/repairs/{rid}/withdraw", self.buyer).get_json()["closed_how"], "withdrawn")
