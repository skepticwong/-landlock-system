"""Official approval must leave plots in the state the rest of the app
expects ("approved"), so owners get a certificate and can list or sell.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
from db import sqlite_db
from db.sqlite_db import db

from tests.test_marketplace_detail_favorites import MarketplaceTestBase


class PlotApprovalTests(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.official = self._user("official")
        db.update("users", {"role": "official"}, eq={"id": self.official["id"]})

    def _review_and_decide(self, plot_id, action):
        opened = self.client.get(f"/api/official/caseload/{plot_id}", headers=self.official["headers"])
        self.assertEqual(opened.status_code, 200, opened.get_json())
        return self.client.post(f"/api/official/caseload/{plot_id}/approve", json={"action": action},
                                headers=self.official["headers"])

    def test_approve_stores_approved_and_issues_certificate(self):
        plot_id = self._plot(status="pending")
        response = self._review_and_decide(plot_id, "approve")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(db.select("plots", eq={"id": plot_id})[0]["status"], "approved")

        certs = self.client.get("/api/certificates", headers=self.seller["headers"]).get_json()
        self.assertIn(f"MLW-{plot_id}", {c["parcelId"] for c in certs})

        parcels = self.client.get("/api/parcels", headers=self.seller["headers"]).get_json()
        mine = [p for p in parcels if p["id"] == f"MLW-{plot_id}"]
        self.assertEqual(mine[0]["status"], "approved")

    def test_approved_plot_can_be_listed(self):
        plot_id = self._plot(status="pending")
        self._review_and_decide(plot_id, "approve")
        self._listing(plot_id)  # asserts 201

    def test_reject_stores_rejected_and_no_certificate(self):
        plot_id = self._plot(status="pending")
        response = self._review_and_decide(plot_id, "reject")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(db.select("plots", eq={"id": plot_id})[0]["status"], "rejected")
        certs = self.client.get("/api/certificates", headers=self.seller["headers"]).get_json()
        self.assertNotIn(f"MLW-{plot_id}", {c["parcelId"] for c in certs})

    def test_startup_migrates_old_action_word_statuses(self):
        approved = self._plot(status="approve")
        rejected = self._plot(status="reject")
        sqlite_db.init_db()
        self.assertEqual(db.select("plots", eq={"id": approved})[0]["status"], "approved")
        self.assertEqual(db.select("plots", eq={"id": rejected})[0]["status"], "rejected")
