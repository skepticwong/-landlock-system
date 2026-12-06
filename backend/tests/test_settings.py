"""System settings (admin) and each person's preferences.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
import os
import subprocess
import sys
from unittest import mock

from db.sqlite_db import db
from utils import settings

from tests.test_units import UnitTestBase, photos


class SettingsTests(UnitTestBase):
    def test_settings_module_imports_before_database_module(self):
        subprocess.run(
            [sys.executable, "-c", "from utils.settings import ensure_tables"],
            cwd=os.path.dirname(os.path.dirname(__file__)),
            check=True,
        )

    def setUp(self):
        super().setUp()
        db.update("users", {"is_superuser": True, "admin_access": True, "role": "admin"}, eq={"id": self.buyer["id"]})
        self.admin = self.buyer

    def tearDown(self):
        for key in settings.SYSTEM_SETTINGS:
            settings.reset(key)
        super().tearDown()

    def _save(self, changes, who=None):
        return self.client.put("/api/admin/settings", json={"changes": changes},
                               headers=(who or self.admin)["headers"])

    def test_defaults_are_the_old_constants(self):
        self.assertEqual(settings.get("min_building_photos"), 2)
        self.assertEqual(settings.get("rental_hold_hours"), 72)
        self.assertEqual(settings.get("land_tax_annual_mwk"), 15000)
        body = self.client.get("/api/admin/settings", headers=self.admin["headers"]).get_json()
        keys = [i["key"] for g in body["groups"] for i in g["items"]]
        self.assertEqual(set(keys), set(settings.SYSTEM_SETTINGS))

    def test_only_admins_can_read_or_change(self):
        self.assertEqual(self.client.get("/api/admin/settings", headers=self.seller["headers"]).status_code, 403)
        self.assertEqual(self._save({"rental_hold_hours": 10}, who=self.seller).status_code, 403)
        self.assertEqual(settings.get("rental_hold_hours"), 72)

    def test_admin_change_is_validated_and_recorded(self):
        self.assertEqual(self._save({"rental_hold_hours": 0}).status_code, 400)
        self.assertEqual(self._save({"rental_hold_hours": 2.5}).status_code, 400)
        self.assertEqual(self._save({"nope": 1}).status_code, 400)
        self.assertEqual(self._save({"max_building_photos": 3, "min_building_photos": 4}).status_code, 400)
        response = self._save({"rental_hold_hours": "24", "notice_banner": "  Water   cut on Friday "})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(settings.get("rental_hold_hours"), 24)
        self.assertEqual(settings.get("notice_banner"), "Water cut on Friday")
        item = next(i for g in response.get_json()["groups"] for i in g["items"] if i["key"] == "rental_hold_hours")
        self.assertTrue(item["changed"])
        self.assertEqual(item["updated_by"], self.admin["id"])
        public = self.client.get("/api/settings/public").get_json()
        self.assertEqual(public["notice_banner"], "Water cut on Friday")
        self.assertNotIn("rental_hold_hours", public)

    def test_reset_goes_back_to_default(self):
        self._save({"land_tax_annual_mwk": 20000})
        self.assertEqual(self.client.delete("/api/admin/settings/land_tax_annual_mwk",
                                            headers=self.admin["headers"]).status_code, 200)
        self.assertEqual(settings.get("land_tax_annual_mwk"), 15000)

    def test_photo_rule_follows_the_setting(self):
        self._save({"min_building_photos": 3})
        response = self.client.post(f"/api/plots/{self.plot_id}/structures", data={
            "label": "Two photos", "structure_type": "apartment", "photos": photos(),
        }, headers=self.seller["headers"], content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least 3", response.get_json()["error"])

    def test_sign_ups_can_be_paused(self):
        self._save({"allow_new_accounts": False})
        response = self.client.post("/api/auth/register", json={
            "full_name": "Late", "email": "late@example.com", "password": "password123", "phone": "0888000111"})
        self.assertEqual(response.status_code, 403)


class PreferenceTests(UnitTestBase):
    def test_preferences_default_and_save(self):
        body = self.client.get("/api/user/me/preferences", headers=self.seller["headers"]).get_json()
        self.assertEqual(body, settings.USER_DEFAULTS)
        response = self.client.put("/api/user/me/preferences", json={"sms_leads": False, "theme": "dark"},
                                   headers=self.seller["headers"])
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["sms_leads"])
        self.assertEqual(response.get_json()["theme"], "dark")
        self.assertFalse(settings.wants_sms(self.seller["id"], "leads"))
        self.assertTrue(settings.wants_sms(self.seller["id"], "rentals"))
        bad = self.client.put("/api/user/me/preferences", json={"theme": "pink"}, headers=self.seller["headers"])
        self.assertEqual(bad.status_code, 400)

    def test_sms_off_means_no_lead_sms(self):
        from utils import leads
        self.client.put("/api/user/me/preferences", json={"sms_leads": False}, headers=self.seller["headers"])
        with mock.patch.object(leads, "send_sms") as sent:
            leads.notify(self.seller["id"], "interest", "t", "m", sms="hello")
            sent.assert_not_called()
            leads.notify(self.buyer["id"], "interest", "t", "m", sms="hello")
            sent.assert_called_once()

    def test_first_name_only(self):
        db.update("users", {"full_name": "Chikondi Banda"}, eq={"id": self.seller["id"]})
        self.assertEqual(settings.display_name(self.seller["id"], "Chikondi Banda"), "Chikondi Banda")
        settings.save_prefs(self.seller["id"], {"show_full_name": False})
        self.assertEqual(settings.display_name(self.seller["id"], "Chikondi Banda"), "Chikondi")

    def test_edit_my_account(self):
        response = self.client.put("/api/user/me", json={"full_name": "  New   Name ", "phone": "+265 999 123 456"},
                                   headers=self.seller["headers"])
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["full_name"], "New Name")
        self.assertEqual(response.get_json()["phone"], "0999123456")
        taken = db.select("users", eq={"id": self.buyer["id"]})[0]["email"]
        clash = self.client.put("/api/user/me", json={"email": taken}, headers=self.seller["headers"])
        self.assertEqual(clash.status_code, 400)
        self.assertEqual(self.client.put("/api/user/me", json={"email": "bad"},
                                         headers=self.seller["headers"]).status_code, 400)
