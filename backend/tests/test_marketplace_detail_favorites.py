"""Tests for FR-1 (public plot detail pages) and FR-3.1 to FR-3.3 (favorites).

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
import itertools
import os
import shutil
import tempfile
import unittest

from db import sqlite_db
from db.sqlite_db import db
from app import app
from utils.geo import polygon_area_m2

_ids = itertools.count(1)


def square(lat, lng, size_deg=0.001):
    """A square boundary roughly size_deg * 111 km on each side."""
    return [
        {"lat": lat, "lng": lng},
        {"lat": lat + size_deg, "lng": lng},
        {"lat": lat + size_deg, "lng": lng + size_deg},
        {"lat": lat, "lng": lng + size_deg},
    ]


class MarketplaceTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._original_db_path = sqlite_db.DB_PATH
        cls._tmpdir = tempfile.mkdtemp()
        sqlite_db.DB_PATH = os.path.join(cls._tmpdir, "test.db")
        sqlite_db.init_db()
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        sqlite_db.DB_PATH = cls._original_db_path
        shutil.rmtree(cls._tmpdir, ignore_errors=True)

    def setUp(self):
        self.district = f"District{next(_ids)}"
        self.seller = self._user("seller")
        self.buyer = self._user("buyer")

    def _user(self, name, verified=True):
        phone = f"0991{next(_ids):06d}"
        response = self.client.post("/api/auth/register", json={
            "full_name": name, "email": f"{name}{phone}@example.com",
            "password": "password123", "phone": phone,
        })
        body = response.get_json()
        if verified:
            db.update("users", {"identity_status": "verified"}, eq={"id": body["user"]["id"]})
        return {
            "id": body["user"]["id"], "phone": phone,
            "headers": {"Authorization": f"Bearer {body['access_token']}"},
        }

    def _plot(self, owner=None, status="verified", points=None, ta="TA One", **extra):
        owner = owner or self.seller
        response = self.client.post("/api/plots", json={
            "plot_name": "Plot", "points": points or square(-13.9, 33.7),
            "district": self.district, "traditional_authority": ta, "village": "Village",
            **extra,
        }, headers=owner["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        plot_id = response.get_json()["id"]
        db.update("plots", {"status": status, "approved_at": "2026-11-01T10:00:00"}, eq={"id": plot_id})
        return plot_id

    def _listing(self, plot_id, owner=None, price=5000000):
        owner = owner or self.seller
        response = self.client.post("/api/listings", json={
            "plot_id": plot_id, "title": "Nice plot", "listing_type": "sale",
            "asking_price": price, "description": "Flat land near the road",
        }, headers=owner["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["id"]


class PublicPlotPageTests(MarketplaceTestBase):
    def test_listed_plot_has_full_public_page(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        response = self.client.get(f"/api/public/plots/{plot_id}")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["available"])
        self.assertEqual(body["listing"]["id"], listing_id)
        self.assertEqual(body["listing"]["asking_price"], 5000000)
        self.assertEqual(len(body["plot"]["boundary"]), 4)
        self.assertGreater(body["plot"]["area_m2"], 10000)
        self.assertTrue(body["verification"]["owner_identity_verified"])
        self.assertEqual(body["verification"]["registry_status"], "verified")
        self.assertEqual(body["verification"]["chief_approval"], "missing")
        types = [event["type"] for event in body["price_history"]]
        self.assertIn("listed", types)
        self.assertIn("registered", types)
        self.assertFalse(body["viewer"]["signed_in"])

    def test_public_page_hides_private_owner_data(self):
        plot_id = self._plot()
        self._listing(plot_id)
        body = self.client.get(f"/api/public/plots/{plot_id}").get_json()
        text = str(body)
        self.assertNotIn(self.seller["phone"], text)
        self.assertNotIn("@example.com", text)
        self.assertNotIn("password", text)
        self.assertNotIn("national_id", text)

    def test_unverified_delisted_and_missing_plots_show_not_available(self):
        pending = self._plot(status="pending")
        self.assertEqual(
            self.client.get(f"/api/public/plots/{pending}").get_json(),
            {"available": False, "reason": "not_verified"},
        )
        unlisted = self._plot()
        self.assertEqual(self.client.get(f"/api/public/plots/{unlisted}").get_json()["reason"], "not_listed")

        delisted = self._plot()
        listing_id = self._listing(delisted)
        self.client.delete(f"/api/listings/{listing_id}", headers=self.seller["headers"])
        response = self.client.get(f"/api/public/plots/{delisted}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"available": False, "reason": "not_listed"})

        missing = self.client.get("/api/public/plots/999999")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.get_json(), {"available": False, "reason": "not_found"})

    def test_plot_that_lost_approval_is_not_shown_even_with_active_listing(self):
        plot_id = self._plot()
        self._listing(plot_id)
        db.update("plots", {"status": "disputed"}, eq={"id": plot_id})
        self.assertEqual(self.client.get(f"/api/public/plots/{plot_id}").get_json()["reason"], "not_verified")

    def test_official_approved_plot_is_shown_including_legacy_spelling(self):
        plot_id = self._plot()
        self._listing(plot_id)
        for stored in ("approved", "approve"):
            db.update("plots", {"status": stored}, eq={"id": plot_id})
            body = self.client.get(f"/api/public/plots/{plot_id}").get_json()
            self.assertTrue(body["available"], stored)
            self.assertEqual(body["verification"]["registry_status"], "approved")

    def test_state_land_is_never_shown(self):
        plot_id = self._plot()
        self._listing(plot_id)
        db.update("plots", {"plot_type": "military", "is_protected": 1}, eq={"id": plot_id})
        self.assertEqual(self.client.get(f"/api/public/plots/{plot_id}").get_json()["reason"], "state_land")

    def test_similar_plots_same_district_similar_area_same_ta_first(self):
        base = self._plot(points=square(-13.9, 33.7))
        self._listing(base)
        other_ta = self._plot(points=square(-13.95, 33.75), ta="TA Two")
        self._listing(other_ta)
        same_ta = self._plot(points=square(-13.92, 33.72))
        self._listing(same_ta)
        too_big = self._plot(points=square(-13.93, 33.73, size_deg=0.01))
        self._listing(too_big)
        unlisted = self._plot(points=square(-13.94, 33.74))

        similar = self.client.get(f"/api/public/plots/{base}").get_json()["similar"]
        ids = [card["plot_id"] for card in similar]
        self.assertEqual(ids, [same_ta, other_ta])
        self.assertNotIn(base, ids)
        self.assertNotIn(unlisted, ids)
        self.assertIsNotNone(similar[0]["distance_m"])

    def test_price_history_shows_relisting_and_price_change(self):
        plot_id = self._plot()
        first = self._listing(plot_id, price=5000000)
        self.client.delete(f"/api/listings/{first}", headers=self.seller["headers"])
        self._listing(plot_id, price=4500000)
        history = self.client.get(f"/api/public/plots/{plot_id}").get_json()["price_history"]
        listed = [e for e in history if e["type"] == "listed"]
        self.assertEqual(len(listed), 2)
        self.assertEqual(listed[0]["price"], 4500000)
        self.assertEqual(listed[0]["price_change"], -500000)
        self.assertIn("delisted", [e["type"] for e in history])

    def test_verification_link_valid_until_owner_or_status_changes(self):
        plot_id = self._plot()
        self._listing(plot_id)
        code = self.client.get(f"/api/public/plots/{plot_id}").get_json()["verification_code"]

        ok = self.client.get(f"/api/public/plots/{plot_id}/verify?code={code}").get_json()
        self.assertTrue(ok["valid"])
        self.assertEqual(ok["verification"]["registry_status"], "verified")

        bad = self.client.get(f"/api/public/plots/{plot_id}/verify?code=deadbeef").get_json()
        self.assertEqual(bad, {"valid": False, "reason": "changed", "checked_at": bad["checked_at"]})

        db.update("plots", {"user_id": self.buyer["id"]}, eq={"id": plot_id})
        stale = self.client.get(f"/api/public/plots/{plot_id}/verify?code={code}").get_json()
        self.assertFalse(stale["valid"])
        self.assertNotIn("verification", stale)

    def test_viewer_flags_follow_the_token(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        self.client.put(f"/api/favorites/{listing_id}", headers=self.buyer["headers"])
        viewer = self.client.get(f"/api/public/plots/{plot_id}", headers=self.buyer["headers"]).get_json()["viewer"]
        self.assertEqual(viewer, {"signed_in": True, "is_owner": False, "is_favorited": True, "offer": None})
        owner_view = self.client.get(f"/api/public/plots/{plot_id}", headers=self.seller["headers"]).get_json()["viewer"]
        self.assertTrue(owner_view["is_owner"])
        # A broken token is treated as a visitor, not an error
        anon = self.client.get(f"/api/public/plots/{plot_id}", headers={"Authorization": "Bearer junk"})
        self.assertEqual(anon.status_code, 200)
        self.assertFalse(anon.get_json()["viewer"]["signed_in"])


class PlotPhotoTests(MarketplaceTestBase):
    def _media(self, plot_id, path, media_type="image"):
        db.insert("plot_media", {"plot_id": plot_id, "media_type": media_type, "file_path": path,
                                 "file_name": "x", "created_at": "2026-11-01T10:00:00"})

    def test_registration_photos_fill_the_gallery_after_listing_photos(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        self._media(plot_id, "/uploads/plots/a.jpg")
        self._media(plot_id, "/uploads/plots/b.mp4", media_type="video")
        db.insert("listing_images", {"listing_id": listing_id, "image_path": "/uploads/listings/c.jpg",
                                     "image_filename": "c.jpg", "created_at": "2026-11-02T10:00:00"})
        images = self.client.get(f"/api/public/plots/{plot_id}").get_json()["listing"]["images"]
        self.assertEqual([(i["image_path"], i["source"]) for i in images],
                         [("/uploads/listings/c.jpg", "listing"), ("/uploads/plots/a.jpg", "registration")])

    def test_marketplace_cards_use_registration_photo_and_skip_unlinked_listings(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        self._media(plot_id, "/uploads/plots/a.jpg")
        legacy = db.insert("land_listings", {"user_id": self.seller["id"], "title": "Old listing",
                                             "listing_type": "sale", "status": "active",
                                             "created_at": "2026-01-01T00:00:00"})
        legacy_id = legacy["id"] if isinstance(legacy, dict) else legacy[0]["id"]
        cards = {c["id"]: c for c in self.client.get("/api/listings").get_json()}
        self.assertNotIn(legacy_id, cards)
        self.assertEqual(cards[listing_id]["images"][0]["image_path"], "/uploads/plots/a.jpg")


class ContactBlockTests(MarketplaceTestBase):
    def test_phone_only_shared_after_seller_consents(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        url = f"/api/plots/{plot_id}/contact"

        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get(url, headers=self.seller["headers"]).get_json()["state"], "own_listing")
        self.assertEqual(self.client.get(url, headers=self.buyer["headers"]).get_json()["state"], "none")

        self.client.post(f"/api/listings/{listing_id}/interest", json={"message": "hi"}, headers=self.buyer["headers"])
        pending = self.client.get(url, headers=self.buyer["headers"]).get_json()
        self.assertEqual(pending["state"], "pending_consent")
        self.assertNotIn("seller_phone", pending)

        self.client.post(f"/api/interests/{pending['interest_id']}/approve", headers=self.seller["headers"])
        shared = self.client.get(url, headers=self.buyer["headers"]).get_json()
        self.assertEqual(shared["state"], "contact_shared")
        self.assertEqual(shared["seller_phone"], self.seller["phone"])


class FavoritesTests(MarketplaceTestBase):
    def test_favorite_requires_login(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        self.assertEqual(self.client.put(f"/api/favorites/{listing_id}").status_code, 401)
        self.assertEqual(self.client.get("/api/favorites").status_code, 401)

    def test_favorite_toggle_is_idempotent_and_per_user(self):
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        headers = self.buyer["headers"]
        self.assertEqual(self.client.put(f"/api/favorites/{listing_id}", headers=headers).status_code, 201)
        self.assertEqual(self.client.put(f"/api/favorites/{listing_id}", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/favorites/ids", headers=headers).get_json(), [listing_id])
        self.assertEqual(self.client.get("/api/favorites/ids", headers=self.seller["headers"]).get_json(), [])

        self.assertEqual(self.client.delete(f"/api/favorites/{listing_id}", headers=headers).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/favorites/{listing_id}", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/favorites/ids", headers=headers).get_json(), [])

    def test_cannot_favorite_missing_or_withdrawn_listing(self):
        self.assertEqual(self.client.put("/api/favorites/999999", headers=self.buyer["headers"]).status_code, 404)
        plot_id = self._plot()
        listing_id = self._listing(plot_id)
        self.client.delete(f"/api/listings/{listing_id}", headers=self.seller["headers"])
        self.assertEqual(self.client.put(f"/api/favorites/{listing_id}", headers=self.buyer["headers"]).status_code, 409)

    def test_saved_plots_page_highlights_status_and_price_changes(self):
        headers = self.buyer["headers"]
        sold_plot = self._plot()
        sold = self._listing(sold_plot)
        repriced_plot = self._plot()
        repriced = self._listing(repriced_plot, price=1000)
        steady_plot = self._plot()
        steady = self._listing(steady_plot)
        for listing_id in (sold, repriced, steady):
            self.client.put(f"/api/favorites/{listing_id}", headers=headers)

        db.update("land_listings", {"status": "sold"}, eq={"id": sold})
        db.update("land_listings", {"asking_price": 900}, eq={"id": repriced})

        saved = {card["listing_id"]: card for card in self.client.get("/api/favorites", headers=headers).get_json()}
        self.assertEqual(set(saved), {sold, repriced, steady})
        self.assertEqual(saved[sold]["changes"], [{"type": "status", "from": "active", "to": "sold"}])
        self.assertFalse(saved[sold]["available"])
        self.assertEqual(saved[repriced]["changes"], [{"type": "price", "from": 1000, "to": 900}])
        self.assertEqual(saved[steady]["changes"], [])
        self.assertTrue(saved[steady]["available"])

        self.client.post("/api/favorites/seen", headers=headers)
        after = self.client.get("/api/favorites", headers=headers).get_json()
        self.assertTrue(all(card["changes"] == [] for card in after))

    def test_saved_plots_points_to_relisted_listing(self):
        headers = self.buyer["headers"]
        plot_id = self._plot()
        first = self._listing(plot_id)
        self.client.put(f"/api/favorites/{first}", headers=headers)
        self.client.delete(f"/api/listings/{first}", headers=self.seller["headers"])
        second = self._listing(plot_id)
        card = self.client.get("/api/favorites", headers=headers).get_json()[0]
        self.assertEqual(card["relisted_listing_id"], second)
        self.assertEqual(card["plot_id"], plot_id)


class GeoTests(unittest.TestCase):
    def test_polygon_area_of_100m_square(self):
        # 0.0009 degrees of latitude is about 100 m
        side = 100 / 111195.0
        pts = [{"lat": 0, "lng": 0}, {"lat": side, "lng": 0}, {"lat": side, "lng": side}, {"lat": 0, "lng": side}]
        self.assertAlmostEqual(polygon_area_m2(pts), 10000, delta=50)

    def test_bad_points_give_none(self):
        self.assertIsNone(polygon_area_m2("not json"))
        self.assertIsNone(polygon_area_m2([{"lat": 1}]))


if __name__ == "__main__":
    unittest.main()
