"""Rentals phase 1: units in a building, caretakers, and vacant units on
the marketplace.

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
import io
PNG_SIG = b'\x89PNG'
import json
import shutil
import tempfile

from db.sqlite_db import db
from routes import units as units_module

from tests.test_marketplace_detail_favorites import MarketplaceTestBase


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def photos(*blobs):
    blobs = blobs or (JPEG, PNG)
    return [(io.BytesIO(b), f"photo{i}." + ('png' if b.startswith(PNG_SIG) else 'jpg')) for i, b in enumerate(blobs)]


class UnitTestBase(MarketplaceTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._photo_dir = tempfile.mkdtemp()
        cls._old_photo_dir = units_module.PHOTO_FOLDER
        units_module.PHOTO_FOLDER = cls._photo_dir

    @classmethod
    def tearDownClass(cls):
        units_module.PHOTO_FOLDER = cls._old_photo_dir
        shutil.rmtree(cls._photo_dir, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.plot_id = self._plot()
        self.building_id = self._building(self.plot_id)

    def _building(self, plot_id, owner=None, label="Area 47 Flats"):
        owner = owner or self.seller
        response = self.client.post(f"/api/plots/{plot_id}/structures", data={
            "label": label, "structure_type": "apartment", "photos": photos(),
        }, headers=owner["headers"], content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["id"]

    def _add(self, body, who=None, building_id=None):
        who = who or self.seller
        return self.client.post(f"/api/buildings/{building_id or self.building_id}/units",
                                json=body, headers=who["headers"])


class UnitTests(UnitTestBase):
    def test_building_with_amenities_can_be_registered(self):
        response = self.client.post(f"/api/plots/{self.plot_id}/structures", data={
            "label": "Block B", "structure_type": "apartment", "amenities": json.dumps(["water", "parking"]),
            "photos": photos(),
        }, headers=self.seller["headers"], content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(response.get_json()["amenities"], ["water", "parking"])

    def test_owner_adds_a_range_of_shops(self):
        response = self._add({"prefix": "S", "range_from": 1, "range_to": 24, "unit_type": "shop",
                              "monthly_rent": 85000})
        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()
        self.assertEqual(len(body["created"]), 24)
        self.assertEqual(body["created"][0]["label"], "S1")
        self.assertEqual(body["created"][-1]["label"], "S24")
        self.assertTrue(all(u["status"] == "vacant" for u in body["created"]))

        building = self.client.get(f"/api/buildings/{self.building_id}", headers=self.seller["headers"]).get_json()
        self.assertEqual(building["role"], "owner")
        self.assertEqual(building["counts"]["total"], 24)
        self.assertEqual(building["counts"]["vacant"], 24)

    def test_padded_range_and_duplicates_are_skipped(self):
        self._add({"prefix": "A", "range_from": 1, "range_to": 10, "pad": True})
        body = self._add({"labels": ["A01", "B1"]}).get_json()
        self.assertEqual([u["label"] for u in body["created"]], ["B1"])
        self.assertEqual(body["skipped"], ["A01"])

    def test_bad_input_is_refused(self):
        self.assertEqual(self._add({"label": ""}).status_code, 400)
        self.assertEqual(self._add({"label": "A1", "unit_type": "castle"}).status_code, 400)
        self.assertEqual(self._add({"label": "A1", "monthly_rent": -5}).status_code, 400)
        self.assertEqual(self._add({"prefix": "S", "range_from": 1, "range_to": 5000}).status_code, 400)
        self.assertEqual(self._add({"label": "<script>"}).status_code, 400)

    def test_strangers_cannot_see_or_change_units(self):
        unit = self._add({"label": "A1"}).get_json()["created"][0]
        self.assertEqual(self.client.get(f"/api/buildings/{self.building_id}",
                                         headers=self.buyer["headers"]).status_code, 403)
        self.assertEqual(self._add({"label": "A2"}, who=self.buyer).status_code, 403)
        self.assertEqual(self.client.put(f"/api/units/{unit['id']}", json={"status": "occupied"},
                                         headers=self.buyer["headers"]).status_code, 403)

    def test_update_and_delete_rules(self):
        unit = self._add({"label": "A1", "monthly_rent": 150000}).get_json()["created"][0]
        response = self.client.put(f"/api/units/{unit['id']}", json={"status": "occupied", "bedrooms": 2},
                                   headers=self.seller["headers"])
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["status"], "occupied")
        self.assertEqual(response.get_json()["bedrooms"], 2)

        refused = self.client.delete(f"/api/units/{unit['id']}", headers=self.seller["headers"])
        self.assertEqual(refused.status_code, 400)
        self.client.put(f"/api/units/{unit['id']}", json={"status": "vacant"}, headers=self.seller["headers"])
        self.assertEqual(self.client.delete(f"/api/units/{unit['id']}",
                                            headers=self.seller["headers"]).status_code, 200)

    def test_rename_cannot_clash(self):
        self._add({"labels": ["A1", "A2"]})
        a2 = [u for u in db.select("units", eq={"structure_id": self.building_id}) if u["label"] == "A2"][0]
        response = self.client.put(f"/api/units/{a2['id']}", json={"label": "a1"}, headers=self.seller["headers"])
        self.assertEqual(response.status_code, 400)


class CaretakerTests(UnitTestBase):
    def test_owner_grants_and_revokes_a_caretaker(self):
        caretaker = self._user("caretaker")
        granted = self.client.post(f"/api/buildings/{self.building_id}/managers",
                                   json={"phone": "+265" + caretaker["phone"][1:]}, headers=self.seller["headers"])
        self.assertEqual(granted.status_code, 201, granted.get_json())

        # The caretaker sees the building and can manage units, but not caretakers
        mine = self.client.get("/api/buildings", headers=caretaker["headers"]).get_json()
        self.assertEqual([(b["id"], b["role"]) for b in mine], [(self.building_id, "caretaker")])
        self.assertEqual(self._add({"label": "C1"}, who=caretaker).status_code, 201)
        other = self._user("other")
        self.assertEqual(self.client.post(f"/api/buildings/{self.building_id}/managers",
                                          json={"phone": other["phone"]},
                                          headers=caretaker["headers"]).status_code, 403)
        building = self.client.get(f"/api/buildings/{self.building_id}", headers=caretaker["headers"]).get_json()
        self.assertEqual(building["managers"], [])

        manager_id = granted.get_json()["id"]
        revoked = self.client.delete(f"/api/buildings/{self.building_id}/managers/{manager_id}",
                                     headers=self.seller["headers"])
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(self._add({"label": "C2"}, who=caretaker).status_code, 403)

    def test_unknown_phone_and_duplicates(self):
        self.assertEqual(self.client.post(f"/api/buildings/{self.building_id}/managers", json={"phone": "0888000000"},
                                          headers=self.seller["headers"]).status_code, 404)
        caretaker = self._user("caretaker")
        first = self.client.post(f"/api/buildings/{self.building_id}/managers", json={"phone": caretaker["phone"]},
                                 headers=self.seller["headers"])
        self.assertEqual(first.status_code, 201)
        again = self.client.post(f"/api/buildings/{self.building_id}/managers", json={"phone": caretaker["phone"]},
                                 headers=self.seller["headers"])
        self.assertEqual(again.status_code, 400)


class GovernmentBuildingTests(UnitTestBase):
    def test_official_manages_units_on_state_land(self):
        official = self._user("official")
        db.update("users", {"role": "official"}, eq={"id": official["id"]})
        state_plot = self._plot(owner=official)
        db.update("plots", {"plot_type": "government", "is_protected": 1}, eq={"id": state_plot})
        building_id = self._building(state_plot, owner=official, label="Civil servant houses")
        self.assertEqual(self._add({"prefix": "H", "range_from": 1, "range_to": 3, "unit_type": "house"},
                                   who=official, building_id=building_id).status_code, 201)
        self.assertEqual(self._add({"label": "X"}, who=self.seller, building_id=building_id).status_code, 403)


class RentalMarketplaceTests(UnitTestBase):
    def _rentals(self, extra):
        # Each test uses its own district, so rows from other tests stay out
        return self.client.get(f"/api/rentals?district={self.district}{extra}")

    def test_only_vacant_advertised_priced_units_are_public(self):
        self._add({"labels": ["A1"], "unit_type": "flat", "bedrooms": 2, "monthly_rent": 150000})
        self._add({"labels": ["A2"], "unit_type": "flat", "bedrooms": 3, "monthly_rent": 250000})
        self._add({"labels": ["A3"], "unit_type": "flat", "monthly_rent": 100000, "advertised": False})
        self._add({"labels": ["A4"], "unit_type": "flat"})  # no rent yet
        self._add({"labels": ["S1"], "unit_type": "shop", "monthly_rent": 60000, "status": "occupied"})

        labels = sorted(r["label"] for r in self._rentals("").get_json())
        self.assertEqual(labels, ["A1", "A2"])
        self.assertEqual([r["label"] for r in self._rentals("&min_bedrooms=3").get_json()], ["A2"])
        self.assertEqual([r["label"] for r in self._rentals("&max_rent=200000").get_json()], ["A1"])
        self.assertEqual(self._rentals("&unit_type=shop").get_json(), [])
        self.assertEqual(self.client.get("/api/rentals?unit_type=castle").status_code, 400)

    def test_building_page_counts_units_left(self):
        self._add({"labels": ["A1", "A2", "A3"], "unit_type": "flat", "bedrooms": 2, "monthly_rent": 150000})
        self._add({"labels": ["A4"], "unit_type": "flat", "monthly_rent": 150000, "status": "occupied"})
        rows = self._rentals("").get_json()
        self.assertEqual({r["building_units"] for r in rows}, {4})
        page = self.client.get(f"/api/rental-buildings/{self.building_id}")
        self.assertEqual(page.status_code, 200)
        body = page.get_json()
        self.assertEqual((body["total_units"], body["units_left"]), (4, 3))
        self.assertEqual(sorted(u["label"] for u in body["units"]), ["A1", "A2", "A3"])
        self.assertNotIn("phone", str(body))
        db.delete("structure_images", eq={"structure_id": self.building_id})
        self.assertEqual(self.client.get(f"/api/rental-buildings/{self.building_id}").status_code, 404)

    def test_public_rental_hides_owner_contact(self):
        unit = self._add({"label": "A1", "monthly_rent": 150000}).get_json()["created"][0]
        body = self.client.get(f"/api/rentals/{unit['id']}").get_json()
        self.assertTrue(body["available"])
        self.assertEqual(body["building_label"], "Area 47 Flats")
        self.assertNotIn(self.seller["phone"], str(body))

    def test_unverified_plot_units_are_hidden(self):
        self._add({"label": "A1", "monthly_rent": 150000})
        db.update("plots", {"status": "pending"}, eq={"id": self.plot_id})
        self.assertEqual(self._rentals("").get_json(), [])

    def test_enquiry_notifies_owner_and_caretakers(self):
        caretaker = self._user("caretaker")
        self.client.post(f"/api/buildings/{self.building_id}/managers", json={"phone": caretaker["phone"]},
                         headers=self.seller["headers"])
        unit = self._add({"label": "A1", "monthly_rent": 150000}).get_json()["created"][0]
        response = self.client.post(f"/api/rentals/{unit['id']}/enquire", json={"message": "Is water included?"},
                                    headers=self.buyer["headers"])
        self.assertEqual(response.status_code, 201, response.get_json())
        for who in (self.seller, caretaker):
            notes = db.select("notifications", eq={"user_id": who["id"], "title": "New rental application"})
            self.assertEqual(len(notes), 1)
            self.assertIn(self.buyer["phone"], notes[0]["message"])
        self.assertEqual(self.client.post(f"/api/rentals/{unit['id']}/enquire", json={},
                                          headers=self.seller["headers"]).status_code, 400)


class BuildingPhotoTests(UnitTestBase):
    def _register(self, files, label="Photo test"):
        return self.client.post(f"/api/plots/{self.plot_id}/structures", data={
            "label": label, "structure_type": "house", "photos": files,
        }, headers=self.seller["headers"], content_type="multipart/form-data")

    def test_building_needs_photos(self):
        no_photos = self.client.post(f"/api/plots/{self.plot_id}/structures",
                                     json={"label": "No photos", "structure_type": "house"},
                                     headers=self.seller["headers"])
        self.assertEqual(no_photos.status_code, 400)
        self.assertIn("photos", no_photos.get_json()["error"])
        self.assertEqual(self._register(photos(JPEG)).status_code, 400)  # one is not enough
        fake = [(io.BytesIO(b"%PDF-1.4 not a photo"), "house.jpg"), (io.BytesIO(JPEG), "b.jpg")]
        self.assertEqual(self._register(fake).status_code, 400)
        ok = self._register(photos())
        self.assertEqual(ok.status_code, 201, ok.get_json())
        self.assertEqual(len(ok.get_json()["photos"]), 2)
        served = self.client.get(ok.get_json()["photos"][0])
        self.assertEqual(served.status_code, 200)
        served.close()

    def test_add_and_remove_photos_keeps_the_minimum(self):
        url = f"/api/buildings/{self.building_id}/photos"
        current = self.client.get(f"/api/buildings/{self.building_id}", headers=self.seller["headers"]).get_json()["photos"]
        self.assertEqual(self.client.delete(f"{url}/{current[0]['id']}", headers=self.seller["headers"]).status_code, 400)
        added = self.client.post(url, data={"photos": photos(PNG)}, headers=self.seller["headers"],
                                 content_type="multipart/form-data")
        self.assertEqual(added.status_code, 201, added.get_json())
        self.assertEqual(len(added.get_json()), 3)
        self.assertEqual(self.client.delete(f"{url}/{current[0]['id']}", headers=self.seller["headers"]).status_code, 200)
        self.assertEqual(self.client.post(url, data={"photos": photos(PNG)}, headers=self.buyer["headers"],
                                          content_type="multipart/form-data").status_code, 403)

    def test_captions_per_photo_and_for_all(self):
        made = self.client.post(f"/api/plots/{self.plot_id}/structures", data={
            "label": "Captioned", "structure_type": "house", "photos": photos(),
            "captions": json.dumps(["  Front   of the house ", ""]),
        }, headers=self.seller["headers"], content_type="multipart/form-data")
        self.assertEqual(made.status_code, 201, made.get_json())
        bid = made.get_json()["id"]
        url = f"/api/buildings/{bid}/photos"
        shown = self.client.get(f"/api/buildings/{bid}", headers=self.seller["headers"]).get_json()["photos"]
        self.assertEqual([p["caption"] for p in shown], ["Front of the house", None])
        one = self.client.put(f"{url}/{shown[1]['id']}", json={"caption": "Kitchen"}, headers=self.seller["headers"])
        self.assertEqual([p["caption"] for p in one.get_json()], ["Front of the house", "Kitchen"])
        every = self.client.put(url, json={"caption": "x" * 300}, headers=self.seller["headers"])
        self.assertEqual({len(p["caption"]) for p in every.get_json()}, {200})
        self.assertEqual(self.client.put(url, json={"caption": "hi"}, headers=self.buyer["headers"]).status_code, 403)
        added = self.client.post(url, data={"photos": photos(PNG), "captions": json.dumps(["Back yard"])},
                                 headers=self.seller["headers"], content_type="multipart/form-data")
        self.assertEqual(added.get_json()[-1]["caption"], "Back yard")

    def test_a_unit_can_have_its_own_photos(self):
        self._add({"labels": ["A1"], "unit_type": "flat", "monthly_rent": 150000})
        unit = self.client.get(f"/api/buildings/{self.building_id}", headers=self.seller["headers"]).get_json()["units"][0]
        self.assertEqual(unit["photos"], [])  # optional
        url = f"/api/units/{unit['id']}/photos"
        added = self.client.post(url, data={"photos": photos(PNG), "captions": json.dumps(["Corner kitchen"])},
                                 headers=self.seller["headers"], content_type="multipart/form-data")
        self.assertEqual(added.status_code, 201, added.get_json())
        own = added.get_json()
        self.assertEqual(own[0]["caption"], "Corner kitchen")
        public = self.client.get(f"/api/rentals/{unit['id']}").get_json()
        self.assertEqual([p["own"] for p in public["photos"]], [True, False, False])  # unit first, then building
        self.assertEqual(public["unit_photo"], own[0]["image_path"])
        self.assertEqual(self.client.post(url, data={"photos": photos(PNG)}, headers=self.buyer["headers"],
                                          content_type="multipart/form-data").status_code, 403)
        too_many = self.client.post(url, data={"photos": photos(*([JPEG] * 8))}, headers=self.seller["headers"],
                                    content_type="multipart/form-data")
        self.assertEqual(too_many.status_code, 400)
        cap = self.client.put(f"{url}/{own[0]['id']}", json={"caption": "Kitchen"}, headers=self.seller["headers"])
        self.assertEqual(cap.get_json()[0]["caption"], "Kitchen")
        gone = self.client.delete(f"{url}/{own[0]['id']}", headers=self.seller["headers"])
        self.assertEqual(gone.get_json(), [])

    def test_units_of_buildings_without_photos_stay_off_the_marketplace(self):
        self._add({"label": "A1", "monthly_rent": 150000})
        self.assertEqual(len(self.client.get(f"/api/rentals?district={self.district}").get_json()), 1)
        db.delete("structure_images", eq={"structure_id": self.building_id})  # an older building
        self.assertEqual(self.client.get(f"/api/rentals?district={self.district}").get_json(), [])
