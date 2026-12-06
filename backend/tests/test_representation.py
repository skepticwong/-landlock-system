"""Helpers acting for an owner, and companies (FR-10).

Runs against a throwaway SQLite file, never backend/landlock.db.
"""
import io
import itertools
from datetime import datetime, timedelta

from db.sqlite_db import db
from utils import access as A

from tests.test_leads import LeadTestBase


class HelperTestBase(LeadTestBase):
    def setUp(self):
        super().setUp()
        self.helper = self._user("helper")
        # a second plot with no listing yet, for "list it for me"
        self.free_plot = self._plot()

    def _invite(self, plot_id=None, capability="list", days=90, who=None, **extra):
        return self.client.post("/api/grants", json={"plot_id": plot_id or self.free_plot, "capability": capability,
                                                     "days": days, **extra},
                                headers=(who or self.seller)["headers"])

    def _grant(self, plot_id=None, capability="list", helper=None):
        code = self._invite(plot_id, capability).get_json()["code"]
        response = self.client.post(f"/api/grants/code/{code}/accept", headers=(helper or self.helper)["headers"])
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def _list(self, plot_id, who, **extra):
        return self.client.post("/api/listings", json={"plot_id": plot_id, "title": "Helper listing",
                                                      "listing_type": "sale", "asking_price": 3000000, **extra},
                                headers=who["headers"])


class GrantTests(HelperTestBase):
    def test_only_owner_invites_and_invite_shows_code(self):
        self.assertEqual(self._invite(who=self.buyer).status_code, 403)
        self.assertEqual(self._invite(capability="everything").status_code, 400)
        self.assertEqual(self._invite(days=7).status_code, 400)
        body = self._invite().get_json()
        self.assertEqual(body["status"], "invited")
        self.assertEqual(len(body["code"]), 8)
        preview = self.client.get(f"/api/grants/code/{body['code']}", headers=self.helper["headers"]).get_json()
        self.assertEqual(preview["capability_label"], "List it for me")
        self.assertNotIn("code", preview)

    def test_invite_by_phone_notifies_helper(self):
        self._invite(phone=self.helper["phone"])
        self.assertIn("Someone asked for your help", [n["title"] for n in self._notifications(self.helper)])
        self.assertEqual(self._invite(phone="0880000000").status_code, 404)

    def test_helper_lists_plot_for_owner(self):
        self.assertEqual(self._list(self.free_plot, self.helper).status_code, 403)
        self._grant()
        response = self._list(self.free_plot, self.helper)
        self.assertEqual(response.status_code, 201, response.get_json())
        listing = response.get_json()
        self.assertEqual(listing["user_id"], self.seller["id"])  # still the owner's listing
        self.assertEqual(listing["created_by"], self.helper["id"])
        history = self.client.get(f"/api/plots/{self.free_plot}/history", headers=self.seller["headers"]).get_json()
        self.assertEqual(history[0]["action"], "listed")
        self.assertEqual(history[0]["via"], "grant")
        self.assertEqual(history[0]["actor_name"], "helper")
        self.assertIn("Your plot is on the marketplace", [n["title"] for n in self._notifications(self.seller)])
        # price change is allowed and recorded
        price = self.client.put(f"/api/listings/{listing['id']}/price", json={"asking_price": 2800000},
                                headers=self.helper["headers"])
        self.assertEqual(price.status_code, 200, price.get_json())
        self.assertEqual(A.history(self.free_plot)[0]["action"], "price_changed")

    def test_scope_is_one_plot(self):
        self._grant()
        # help on free_plot gives nothing on the owner's other listing
        self.assertEqual(self.client.put(f"/api/listings/{self.listing_id}/price", json={"asking_price": 1},
                                         headers=self.helper["headers"]).status_code, 403)

    def test_inquiries_helper_answers_but_cannot_edit(self):
        self._grant(self.plot_id, "inquiries")
        lead_id = self._contact().get_json()["id"]
        leads = self.client.get("/api/leads", headers=self.helper["headers"]).get_json()["leads"]
        mine = next(l for l in leads if l["id"] == lead_id)
        self.assertEqual(mine["acting_for"]["owner_id"], self.seller["id"])
        self.assertEqual(self.client.post(f"/api/interests/{lead_id}/approve",
                                          headers=self.helper["headers"]).status_code, 200)
        sent = self.client.post(f"/api/interests/{lead_id}/messages", json={"message": "Yes, still available"},
                                headers=self.helper["headers"])
        self.assertEqual(sent.status_code, 201, sent.get_json())
        self.assertEqual(self.client.put(f"/api/listings/{self.listing_id}/price", json={"asking_price": 1},
                                         headers=self.helper["headers"]).status_code, 403)
        # starting the sale stays with the owner
        self.assertEqual(self.client.get(f"/api/leads/{lead_id}/sale-prefill",
                                         headers=self.helper["headers"]).status_code, 403)

    def test_offers_need_co_manage(self):
        self._grant(self.plot_id, "list")
        offer = self.client.post(f"/api/listings/{self.listing_id}/offers", json={"amount": 4000000},
                                 headers=self.buyer["headers"]).get_json()
        self.assertEqual(self.client.post(f"/api/offers/{offer['id']}/accept",
                                          headers=self.helper["headers"]).status_code, 404)
        self._grant(self.plot_id, "co_manage")  # replaces the first help
        mine = self.client.get("/api/offers?role=seller", headers=self.helper["headers"]).get_json()
        self.assertEqual(mine[0]["id"], offer["id"])
        self.assertTrue(mine[0]["my_turn"])
        accepted = self.client.post(f"/api/offers/{offer['id']}/counter", json={"amount": 4500000},
                                    headers=self.helper["headers"])
        self.assertEqual(accepted.status_code, 200, accepted.get_json())
        self.assertEqual(A.history(self.plot_id)[0]["action"], "offer_counter")
        self.assertEqual(len(db.select("representation_grants", eq={"status": "active", "plot_id": self.plot_id,
                                                                     "grantee_id": self.helper["id"]})), 1)

    def test_owner_revokes_and_help_expires(self):
        grant = self._grant()
        self.client.post(f"/api/grants/{grant['id']}/end", headers=self.seller["headers"])
        self.assertEqual(self._list(self.free_plot, self.helper).status_code, 403)
        self.assertIn("Help on a plot ended", [n["title"] for n in self._notifications(self.helper)])
        grant = self._grant()
        db.update("representation_grants", {"expires_at": (datetime.now() - timedelta(minutes=1)).isoformat()},
                  eq={"id": grant["id"]})
        self.assertEqual(self._list(self.free_plot, self.helper).status_code, 403)
        self.assertEqual(db.select("representation_grants", eq={"id": grant["id"]})[0]["status"], "expired")

    def test_code_works_once_and_not_for_owner(self):
        code = self._invite().get_json()["code"]
        self.assertEqual(self.client.post(f"/api/grants/code/{code}/accept",
                                          headers=self.seller["headers"]).status_code, 400)
        self.client.post(f"/api/grants/code/{code}/accept", headers=self.helper["headers"])
        self.assertEqual(self.client.post(f"/api/grants/code/{code}/accept",
                                          headers=self.buyer["headers"]).status_code, 404)

    def test_work_summary(self):
        self.assertEqual(self.client.get("/api/me/work", headers=self.helper["headers"]).get_json()["helping"], 0)
        self._grant()
        listing = self.client.get("/api/grants", headers=self.helper["headers"]).get_json()
        self.assertEqual(listing["helping"][0]["owner_name"], "seller")
        self.assertEqual(self.client.get("/api/me/work", headers=self.helper["headers"]).get_json()["helping"], 1)


_regs = itertools.count(1000)


class OrgTests(HelperTestBase):
    def _admin(self):
        admin = self._user("admin")
        db.update("users", {"is_superuser": True, "admin_access": True}, eq={"id": admin["id"]})
        return admin

    def _org(self, who=None, **extra):
        self.reg = extra.pop("reg_number", None) or f"COR-{next(_regs)}"
        data = {"name": "Kwacha Homes", "reg_number": self.reg, "kind": "agency", "phone": "0999000111",
                "document": (io.BytesIO(b"%PDF-1.4 test"), "cert.pdf"), **extra}
        return self.client.post("/api/orgs", data=data, content_type="multipart/form-data",
                                headers=(who or self.seller)["headers"])

    def test_company_needs_admin_check_before_listing(self):
        admin = self._admin()
        org = self._org().get_json()
        self.assertEqual(org["verification_status"], "pending")
        self.assertEqual(org["my_role"], "owner")
        self.assertEqual(self._org(reg_number=self.reg.lower()).status_code, 409)
        self.assertEqual(self.client.get(f"/api/orgs/{org['id']}").status_code, 404)  # not public yet
        self.assertEqual(self._list(self.free_plot, self.seller, org_id=org["id"]).status_code, 403)
        queue = self.client.get("/api/admin/orgs", headers=admin["headers"]).get_json()
        self.assertIn(org["id"], [o["id"] for o in queue["orgs"]])
        doc = self.client.get(f"/api/admin/orgs/{org['id']}/document", headers=admin["headers"])
        self.assertEqual(doc.status_code, 200)
        self.assertEqual(self.client.post(f"/api/admin/orgs/{org['id']}", json={"action": "reject"},
                                          headers=admin["headers"]).status_code, 400)  # needs a reason
        self.client.post(f"/api/admin/orgs/{org['id']}", json={"action": "verify"}, headers=admin["headers"])
        listing = self._list(self.free_plot, self.seller, org_id=org["id"]).get_json()
        self.assertEqual(listing["org_id"], org["id"])
        public = self.client.get(f"/api/orgs/{org['id']}").get_json()
        self.assertTrue(public["verified"])
        self.assertEqual(public["listings"][0]["id"], listing["id"])
        page = self.client.get(f"/api/public/plots/{self.free_plot}").get_json()
        self.assertEqual(page["listing"]["org"]["name"], "Kwacha Homes")

    def test_team_roles(self):
        admin = self._admin()
        org = self._org().get_json()
        self.client.post(f"/api/admin/orgs/{org['id']}", json={"action": "verify"}, headers=admin["headers"])
        manager, agent = self._user("manager"), self._user("agent")
        add = lambda who, role, by=None: self.client.post(  # noqa: E731
            f"/api/orgs/{org['id']}/members", json={"phone": who["phone"], "member_role": role},
            headers=(by or self.seller)["headers"])
        self.assertEqual(add(manager, "manager").status_code, 201)
        self.assertEqual(add(agent, "agent", by=manager).status_code, 201)
        self.assertEqual(add(self.buyer, "owner", by=manager).status_code, 403)
        self.assertEqual(add(agent, "agent").status_code, 409)
        listing = self._list(self.free_plot, self.seller, org_id=org["id"]).get_json()
        # the manager can manage every company listing, the agent only their own
        self.assertEqual(self.client.put(f"/api/listings/{listing['id']}/price", json={"asking_price": 2500000},
                                         headers=manager["headers"]).status_code, 200)
        self.assertEqual(self.client.put(f"/api/listings/{listing['id']}/price", json={"asking_price": 2400000},
                                         headers=agent["headers"]).status_code, 403)
        entry = A.history(self.free_plot)[0]
        self.assertEqual((entry["via"], entry["actor_name"]), ("org", "manager"))
        # managers cannot remove each other; the last owner cannot leave
        self.assertEqual(self.client.delete(f"/api/orgs/{org['id']}/members/{self.seller['id']}",
                                            headers=manager["headers"]).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/orgs/{org['id']}/members/{self.seller['id']}",
                                            headers=self.seller["headers"]).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/orgs/{org['id']}/members/{agent['id']}",
                                            headers=manager["headers"]).status_code, 200)
        work = self.client.get("/api/me/work", headers=manager["headers"]).get_json()
        self.assertEqual(work["orgs"][0]["member_role"], "manager")

    def test_unverified_person_cannot_start_company(self):
        stranger = self._user("stranger", verified=False)
        self.assertEqual(self._org(who=stranger).status_code, 403)


class CompanyInboxTests(HelperTestBase):
    """A buyer who writes about a company listing deals with the company's agent."""
    _admin = OrgTests._admin
    _org = OrgTests._org

    def setUp(self):
        super().setUp()
        admin = self._admin()
        self.org = self._org().get_json()
        self.client.post(f"/api/admin/orgs/{self.org['id']}", json={"action": "verify"}, headers=admin["headers"])
        self.manager = self._user("manager")
        for who, role in ((self.helper, "agent"), (self.manager, "manager")):
            self.client.post(f"/api/orgs/{self.org['id']}/members", json={"phone": who["phone"], "member_role": role},
                             headers=self.seller["headers"])
        # The agent lists the owner's plot under the company
        self._grant(self.free_plot, "co_manage")
        made = self._list(self.free_plot, self.helper, org_id=self.org["id"])
        self.assertEqual(made.status_code, 201, made.get_json())
        self.co_listing = made.get_json()["id"]

    def notes(self, who, type_):
        return [n for n in db.select("notifications", eq={"user_id": who["id"]}) if n["type"] == type_]

    def test_enquiry_reaches_agent_and_buyer_sees_company(self):
        before = {k: len(self.notes(w, "interest")) for k, w in (("a", self.helper), ("m", self.manager), ("o", self.seller))}
        sent = self.client.post(f"/api/listings/{self.co_listing}/interest", json={"message": "Is it still available?"},
                                headers=self.buyer["headers"])
        self.assertEqual(sent.status_code, 201, sent.get_json())
        lead = sent.get_json()
        self.assertEqual(lead["sellerName"], "Kwacha Homes · helper")
        self.assertEqual(lead["sellerPhone"], "")  # still private until they accept
        self.assertEqual(len(self.notes(self.helper, "interest")), before["a"] + 1)
        self.assertEqual(len(self.notes(self.manager, "interest")), before["m"] + 1)
        self.assertEqual(len(self.notes(self.seller, "interest")), before["o"] + 1)
        # Company home for the agent: one new enquiry waiting
        work = [o for o in self.client.get("/api/orgs/mine", headers=self.helper["headers"]).get_json()
                if o["id"] == self.org["id"]][0]["work"]
        self.assertEqual((work["enquiries_new"], work["listings_live"]), (1, 1))
        self.assertEqual(work["needs"][0]["href"], f"/leads?c={lead['id']}")
        agent_leads = self.client.get("/api/leads", headers=self.helper["headers"]).get_json()
        agent_leads = agent_leads.get("leads", agent_leads) if isinstance(agent_leads, dict) else agent_leads
        self.assertEqual([x["org_id"] for x in agent_leads if x["id"] == lead["id"]], [self.org["id"]])

        # The agent accepts; the buyer gets the agent's phone, not the owner's
        ok = self.client.post(f"/api/interests/{lead['id']}/approve", headers=self.helper["headers"])
        self.assertEqual(ok.status_code, 200, ok.get_json())
        mine = [x for x in self.client.get("/api/interests/my", headers=self.buyer["headers"]).get_json()
                if x["id"] == lead["id"]][0]
        self.assertEqual(mine["sellerPhone"], self.helper["phone"])
        self.assertEqual(mine["seller_org"]["name"], "Kwacha Homes")
        self.assertIn("Kwacha Homes replied", [n["title"] for n in self.notes(self.buyer, "interest")])

        # The buyer's chat message reaches the agent
        self.client.post(f"/api/interests/{lead['id']}/messages", json={"message": "Can I see it Saturday?"},
                         headers=self.buyer["headers"])
        self.assertTrue(any(n["title"].startswith("New message") for n in self.notes(self.helper, "interest")))
        chat = self.client.get(f"/api/interests/{lead['id']}/messages", headers=self.helper["headers"]).get_json()
        self.assertEqual(len(chat), 2)

        # On the plot page the agent is not offered "Contact the owner"
        state = self.client.get(f"/api/plots/{self.free_plot}/contact", headers=self.helper["headers"]).get_json()
        self.assertEqual(state["state"], "own_listing")
        page = self.client.get(f"/api/public/plots/{self.free_plot}").get_json()
        self.assertEqual(page["listing"]["face"]["agent_name"], "helper")

    def test_offer_reaches_agent(self):
        sent = self.client.post(f"/api/listings/{self.co_listing}/offers", json={"amount": 2800000},
                                headers=self.buyer["headers"])
        self.assertEqual(sent.status_code, 201, sent.get_json())
        self.assertTrue(self.notes(self.helper, "offer"))
        self.assertTrue(self.notes(self.manager, "offer"))
