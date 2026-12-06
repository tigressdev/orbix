"""HTTP contract of the Travel Cost Intelligence routes: auth, own-user writes only, read-only view of the other traveler,
server-side validation, scenario isolation, and no finance in the share payload. Uses a temp SQLite (no network, no paid API)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel import auth  # noqa: E402

BASE = "/api/intel/itinerary/finance"


def call(app, method, path, body=None, cookie=""):
    from flightintel.webapp import dispatch
    headers = {"host": "localhost:1", "cookie": cookie}
    code, ctype, data, extra = dispatch(app, method, path, headers, json.dumps(body).encode() if body is not None else b"", None, static=False)
    return code, json.loads(data), dict(extra)


class FinanceRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.saved = {k: os.environ.get(k) for k in ("FI_DB", "FI_SESSION_SECRET", "FI_USERS", "UPSTASH_REDIS_REST_URL", "KV_REST_API_URL")}
        for k in ("UPSTASH_REDIS_REST_URL", "KV_REST_API_URL"):
            os.environ.pop(k, None)
        os.environ["FI_DB"] = str(Path(cls.tmp) / "t.sqlite")
        os.environ["FI_SESSION_SECRET"] = "test-secret-" + "x" * 20
        os.environ["FI_USERS"] = json.dumps({
            "ana": {"name": "Ana", "hash": auth.hash_password("pw-ana-1"), "owner": True},
            "bia": {"name": "Bia", "hash": auth.hash_password("pw-bia-2")}})
        from flightintel.webapp import App
        cls.app = App(False)
        cls.ana = cls.login("ana", "pw-ana-1")
        cls.bia = cls.login("bia", "pw-bia-2")

    @classmethod
    def tearDownClass(cls):
        for k, v in cls.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    @classmethod
    def login(cls, user, pw):
        _, _, extra = call(cls.app, "POST", "/api/login", {"username": user, "password": pw})
        return extra.get("Set-Cookie", "").split(";")[0]

    def asm(self, aid="ASM_FOOD", amount=30):
        return {"id": aid, "category": "food", "label": "Food", "amount": amount, "currency": "EUR", "basis": "per_person_day", "days": 10, "travelers": ["Helen"]}

    def test_requires_login(self):
        for m, p in (("GET", BASE), ("GET", BASE + "/assumptions"), ("POST", BASE + "/scenario"), ("PUT", BASE + "/assumptions")):
            self.assertEqual(call(self.app, m, p, {} if m in ("POST", "PUT") else None)[0], 401, p)

    def test_own_write_other_read_only(self):
        self.assertEqual(call(self.app, "PUT", BASE + "/assumptions", {"assumptions": [self.asm()]}, self.ana)[0], 200)
        code, mine, _ = call(self.app, "GET", BASE + "/assumptions", cookie=self.ana)
        self.assertEqual((code, mine["read_only"], len(mine["assumptions"])), (200, False, 1))
        self.assertEqual(mine["assumptions"][0]["owner"], "ana")
        code, theirs, _ = call(self.app, "GET", BASE + "/assumptions?user=ana", cookie=self.bia)
        self.assertEqual((code, theirs["read_only"], theirs["writable"], len(theirs["assumptions"])), (200, True, False, 1))
        # Bia's PUT can never target Ana: the server writes only the signed-in user's document.
        call(self.app, "PUT", BASE + "/assumptions?user=ana", {"assumptions": [], "user": "ana"}, self.bia)
        self.assertEqual(len(call(self.app, "GET", BASE + "/assumptions", cookie=self.ana)[1]["assumptions"]), 1)
        self.assertEqual(call(self.app, "GET", BASE + "/assumptions?user=nobody", cookie=self.ana)[0], 400)

    def test_validation_is_server_side(self):
        for bad in ([{"id": "x", "category": "food"}], [self.asm() | {"category": "casino"}], [self.asm() | {"amount": -1}],
                    [self.asm() | {"currency": "XYZ"}], [self.asm() | {"travelers": ["Mallory"]}], [self.asm(), self.asm()], "nope"):
            self.assertEqual(call(self.app, "PUT", BASE + "/assumptions", {"assumptions": bad}, self.bia)[0], 400, bad)

    def test_assumptions_stay_out_of_baseline_and_scenario_is_not_saved(self):
        call(self.app, "PUT", BASE + "/assumptions", {"assumptions": [self.asm("ASM_X", 30)]}, self.bia)
        _, base, _ = call(self.app, "GET", BASE, cookie=self.bia)
        row = next(r for r in base["expense_rows"] if r["expense_id"] == "ASM_X")
        self.assertFalse(row["in_baseline"])
        self.assertEqual(row["amount"]["EUR"], "300.00")
        self.assertEqual(base["assumptions_of"]["user"], "bia")
        code, sc, _ = call(self.app, "POST", BASE + "/scenario", {"overrides": {"include_optional": ["ASM_X"]}}, self.bia)
        self.assertEqual(code, 200)
        self.assertEqual(sc["scenario"]["delta_per_person_projected_eur"]["Helen"], "300.00")
        _, again, _ = call(self.app, "GET", BASE, cookie=self.bia)
        self.assertEqual(again["per_person"], base["per_person"])           # the what-if did not persist anywhere

    def test_scenario_cannot_change_confirmed_rows(self):
        code, body, _ = call(self.app, "POST", BASE + "/scenario", {"overrides": {"prices": {"EXP_F01_F08_BUNDLE": {"amount": 1}}}}, self.ana)
        self.assertEqual(code, 400)
        self.assertIn("confirmed", body["error"])

    def test_viewer_sees_other_travelers_assumptions_read_only(self):
        call(self.app, "PUT", BASE + "/assumptions", {"assumptions": [self.asm("ASM_ANA")]}, self.ana)
        _, f, _ = call(self.app, "GET", BASE + "?user=ana", cookie=self.bia)
        self.assertTrue(f["assumptions_of"]["read_only"])
        self.assertIn("ASM_ANA", {r["expense_id"] for r in f["expense_rows"]})

    def test_share_payload_has_no_finance(self):
        code, share, _ = call(self.app, "GET", "/api/intel/itinerary/share", cookie=self.ana)
        self.assertEqual(code, 200)
        blob = json.dumps(share)
        for k in ("expense_rows", "cashflows", "per_person", "payment_responsibility", "finance-assumptions", "ASM_"):
            self.assertNotIn(k, blob)


if __name__ == "__main__":
    unittest.main()
