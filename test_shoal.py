import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import catalog as cat
from demo import fixture
from profile_csv import Invalid, profile, score
from server import serve


class Profiling(TestCase):
    def test_inference(self):
        csv = '\ufeffcode,reading,when,flag,empty,region,time\r\n001,3,2024-02-29,true,NA,"A,B",2024-02-29T12:30:00Z\r\n002,3.5,,false,,,\r\n'
        v = profile(csv)
        self.assertEqual(v["sha256"], hashlib.sha256(csv.encode()).hexdigest())
        self.assertEqual(
            [c["type"] for c in v["columns"]],
            ["text", "decimal", "date", "boolean", "empty", "text", "datetime"],
        )
        self.assertEqual(v["rows"], 2)
        self.assertEqual(v["columns"][4]["nulls"], 2)
        self.assertEqual(v["columns"][2]["distinct"], 1)
        self.assertEqual(v["schema"], profile(csv.replace("001", "007"))["schema"])
        self.assertNotEqual(v["sha256"], profile(csv.replace("\r", ""))["sha256"])
        self.assertEqual(v, profile(csv))

    def test_reject_malformed(self):
        for csv in (
            "",
            "x\n",
            "x,X\n1,2",
            ",x\n2,3",
            "x\n1,2",
            'x\n"unclosed',
            "x\n\0",
            "x\n" + "a" * 140000,
        ):
            with self.subTest(csv=csv[:10]), self.assertRaises(Invalid):
                profile(csv)

    def test_scientific(self):
        v = profile("a,b,c\n.1e2,1.E-2,001")
        self.assertEqual(
            [c["type"] for c in v["columns"]], ["decimal", "decimal", "text"]
        )

    def test_units(self):
        a, b, c = profile("temp_c,temperature_c,temperature_f\n1,2,3")["columns"]
        self.assertEqual(score(a, b, 1, 1)["score"], 100)
        self.assertTrue(score(a, c, 1, 1)["unit_warning"])
        self.assertEqual(score(a, c, 1, 1)["score"], 80)


class Store(TestCase):
    def setUp(self):
        self.db = cat.connect(":memory:")
        cat.init(self.db)
        self.addCleanup(self.db.close)
        cat.add(self.db, "station_id,temp_c,retired\nB7,12,x", "Buoys")
        cat.add(self.db, "site_code,temperature_c\nB7,14", "Station logs")

    def test_index_diff_and_rejections(self):
        db = self.db
        self.assertEqual(cat.search(db, "thermal")["total"], 2)
        self.assertEqual(cat.search(db, "retired")["total"], 1)
        self.assertEqual(cat.similar(db, 1, 1, 0)[0]["name"], "site_code")
        csv = "temp_c,station_id,fresh\n12.5,B7,true\n,B8,false"
        cat.add(db, csv, dataset=1, base=1)
        self.assertEqual(cat.search(db, "retired")["total"], 0)
        self.assertEqual(cat.search(db, "fresh")["total"], 1)
        d = cat.diff(db, 1, 1, 2)
        self.assertEqual(d["added"], ["fresh"])
        self.assertEqual(d["removed"], ["retired"])
        self.assertTrue(d["reordered"])
        self.assertEqual(d["rows"], 1)
        self.assertIn(
            {
                "name": "temp_c",
                "field": "type",
                "before": "integer",
                "after": "decimal",
            },
            d["changed"],
        )
        with self.assertRaises(Invalid):
            cat.add(db, csv, dataset=1, base=2)
        with self.assertRaises(Invalid):
            cat.add(db, "x\n1", dataset=1, base=1)
        self.assertEqual(cat.detail(db, 1)["rev"], 2)
        self.assertNotIn("B7", json.dumps(cat.export(db)))

    def test_lineage(self):
        db = self.db
        cat.add(db, "x\n1", "Archive")
        cat.link(db, 1, 2)
        cat.link(db, 2, 3)
        for parent, child in [(1, 1), (3, 1), (1, 2), (1, 7)]:
            with self.assertRaises(Invalid):
                cat.link(db, parent, child)
        self.assertEqual(
            cat.detail(db, 3)["parents"], [{"id": 2, "title": "Station logs"}]
        )
        cat.link(db, 2, 3, remove=True)
        self.assertEqual(cat.detail(db, 3)["parents"], [])

    def test_transfer(self):
        cat.add(self.db, "x\n1", dataset=1, base=1)
        cat.link(self.db, 1, 2)
        snap = cat.export(self.db)
        db = cat.connect(":memory:")
        self.addCleanup(db.close)
        cat.init(db)
        for invalidation in ["schema", "cycle", "unknown", "bad_count", "duplicate"]:
            bad = copy.deepcopy(snap)
            entry = bad["datasets"][-1]
            if invalidation == "schema":
                entry["versions"][0]["schema"] = "x"
            elif invalidation == "cycle":
                bad["edges"].append(["Station logs", "Buoys"])
            elif invalidation == "unknown":
                entry["extra"] = True
            elif invalidation == "bad_count":
                entry["versions"][0]["columns"][0]["nulls"] = 3
            else:
                entry["title"] = "buoys"
            with self.assertRaises(Invalid):
                cat.restore(db, bad)
            self.assertEqual(cat.search(db)["total"], 0)
        cat.restore(db, snap)
        self.assertEqual(cat.export(db), snap)
        self.assertEqual(cat.search(db, "thermal")["total"], 1)

    def test_demo(self):
        data = fixture()
        v = data["datasets"][0]["versions"][0]
        self.assertEqual(v["rows"], 344)
        self.assertEqual(
            v["sha256"],
            "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93",
        )
        cat.restore(self.db, data)
        self.assertEqual(
            cat.search(self.db, "flipper")["items"][0]["title"], "Palmer penguins"
        )


class Http(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data.sqlite"
        self.http = serve(self.path, 0)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        Thread(target=self.http.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.http.server_port}/api/"

    def request(self, path, body=None, status=200, **headers):
        data = None if body is None else json.dumps(body).encode()
        req = Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", **headers},
        )
        try:
            res = urlopen(req, timeout=5)
        except HTTPError as e:
            res = e
        with res:
            self.assertEqual(res.status, status)
            return json.load(res)

    def test_ui_api(self):
        self.request("add", {"title": "Waves", "csv": "x\n1"})
        self.request("add", {"dataset": 1, "base": 1, "csv": "wave\n2"})
        self.assertEqual(self.request("search?q=swell")["total"], 1)
        self.assertEqual(self.request("diff?id=1&from=1&to=2")["removed"], ["x"])
        self.assertEqual(self.request("dataset?id=1&rev=2")["profile"]["rows"], 1)
        saved = self.request("export")
        self.request("import", saved, 400)
        self.assertEqual(saved, self.request("export"))
        db = cat.connect(self.path)
        self.addCleanup(db.close)
        self.assertEqual(cat.export(db), saved)

    def test_ambiguous_input(self):
        req = Request(
            self.base + "add",
            data=b'{"title":"one","title":"two","csv":"X\\n1"}',
            headers={"Content-Type": "application/json"},
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(req, timeout=5)
        with caught.exception as res:
            self.assertEqual(res.code, 400)
            self.assertIn("Duplicate", json.load(res)["error"])
        self.assertEqual(self.request("search")["total"], 0)

    def test_errors(self):
        self.request("search", status=403, Host="external.invalid")
        self.request("add", {}, 403, Origin="https://external.invalid")
        self.request("add", {}, 400, **{"Content-Type": "text/plain"})
        self.request("add", {"csv": "x\n1", "title": "\ud800"}, 400)
        self.request("search?q=%22%28", status=400)
        self.request("dataset?id=-1", status=400)
        self.request("import", {"format": "bogus"}, 400)
        self.assertEqual(self.request("search")["total"], 0)
