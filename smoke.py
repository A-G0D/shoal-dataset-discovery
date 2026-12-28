"""Optional end-to-end Chromium test with the real entry point and scratch DBs."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


@contextmanager
def launch(db, *args):
    proc = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).with_name("server.py")),
            "--db",
            str(db),
            "--port",
            "0",
            *args,
        ],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        yield proc.stdout.readline().split()[2]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def run(page, folder):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_default_timeout(5000)
    loc = page.locator

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def send(name, data):
        loc("#file").set_input_files(
            {"name": name, "mimeType": "text/plain", "buffer": data}
        )
        loc("dialog .primary").click()

    path = folder / "demo.sqlite"
    with launch(path, "--demo") as url:
        page.goto(url)
        expect(loc("h1")).to_have_text("Coastal buoy readings")
        expect(loc("tbody tr")).to_have_count(8)
        click("Find matches for water_temp_c")
        expect(loc(".match").first).to_contain_text("avg_water_temperature_c")
        loc(".match").first.click()
        expect(loc("h1")).to_have_text("Daily water averages")
        click("Lineage")
        expect(loc(".node")).to_contain_text("Coastal buoy readings")
        loc("#search").fill("flipper")
        expect(loc("h1")).to_have_text("Palmer penguins")
        click("Add dataset")
        loc("#title").fill("Drift <b>markers</b>")
        send("bad.csv", b"id,id\n0,1")
        expect(loc(".error")).to_contain_text("Duplicate")
        csv = b"\xef\xbb\xbfdrift_m,station_id\r\n2,A\r\n"
        send("drift.csv", csv)
        expect(loc("h1")).to_have_text("Drift <b>markers</b>")
        expect(loc("h1 b")).to_have_count(0)
        expect(loc(".meta .digest")).to_contain_text(
            hashlib.sha256(csv).hexdigest()[:10]
        )
        click("Add version")
        send("update.csv", b"drift_m,station_id,qc\n2.1,A,true\n3.4,B,false")
        expect(loc("#diff")).to_contain_text("Added")
        loc("#inspect").select_option("1")
        expect(loc(".meta")).to_contain_text("2 columns")
        click("Latest")
        expect(loc(".meta")).to_contain_text("3 columns")
        click("Lineage")
        click("Link upstream")
        loc("#lookup").fill("registry")
        loc("#choices .item").filter(has_text="Station registry").click()
        expect(loc(".node")).to_contain_text("Station registry")
        click("Transfer")
        with page.expect_download() as download:
            loc("a[download]").click()
        payload = download.value.path().read_bytes()
        assert len(json.loads(payload)["datasets"]) == 12
    with launch(path) as url:
        page.goto(url)
        expect(loc("h1")).to_have_text("Drift <b>markers</b>")
        click("Lineage")
        expect(loc(".node")).to_contain_text("Station registry")
    with launch(folder / "restored.sqlite") as url:
        page.goto(url)
        expect(loc("#total")).to_have_text("0")
        click("Transfer")
        send("backup.json", payload)
        expect(loc("#total")).to_have_text("12")
        page.set_viewport_size({"width": 390, "height": 844})
        page.reload()
        loc("#results .item").first.click()
        expect(loc(".meta")).to_contain_text("3 columns")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        click("Lineage")
        expect(loc(".node")).to_contain_text("Station registry")
        click("Catalog")
        expect(loc("#search")).to_be_visible()
    assert not errors, errors
    print(
        "PASS • schema, matches, search, invalid and valid CSV, version diff, lineage, restart, export, mobile restore"
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder, sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium")
        )
        print(f"Chromium {browser.version}")
        run(browser.new_page(viewport={"width": 1366, "height": 900}), Path(folder))
        browser.close()
