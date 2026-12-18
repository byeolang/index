import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import updateToolchains as ut  # noqa: E402

URL = "https://example.com/dl/"


def manifest(ver, arch, os_):
    return (f'def header\n    schemaVer := 1\n    ver := {ver}\n    arch := "{arch}"\n'
            f'    os := "{os_}"\n\ndef byeol\n    path := "./byeol"\n')


class updateToolchainsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.served = {}

    def tearDown(self):
        shutil.rmtree(self.dir)

    def makeZip(self, name, files=None):
        ver, _, arch, os_ = ut.NAME.match(name).groups()
        files = files if files is not None else {f"{name}/toolchain.stela": manifest(ver, arch, os_),
                                                 f"{name}/byeol": "#!/bin/sh\n"}
        path = os.path.join(self.dir, "src-" + name + ".zip")
        with zipfile.ZipFile(path, "w") as z:
            for n, body in files.items():
                z.writestr(n, body)
        self.served[URL + name + ".zip"] = path
        return {"name": name + ".zip", "browser_download_url": URL + name + ".zip",
                "digest": "sha256:" + ut.sha256Of(path)}

    def fetch(self, url, path):
        shutil.copy(self.served[url], path)

    def collect(self, releases, listed=()):
        work = os.path.join(self.dir, "work")
        os.makedirs(work, exist_ok=True)
        return ut.collect(releases, set(listed), work, self.fetch)

    def test_addsNewToolchainsInVersionOrder(self):
        rels = [{"assets": [self.makeZip("byeol-0.2.14-release-x64-linux")]},
                {"assets": [self.makeZip("byeol-0.2.13-release-arm64-macos"),
                            self.makeZip("byeol-0.2.13-release-x64-linux")]}]
        entries, skipped = self.collect(rels)
        self.assertEqual([e["name"] for e in entries],
                         ["byeol-0.2.13-release-arm64-macos", "byeol-0.2.13-release-x64-linux",
                          "byeol-0.2.14-release-x64-linux"])
        self.assertEqual(skipped, [])

    def test_skipsListedOnesAndOtherAssets(self):
        rels = [{"assets": [self.makeZip("byeol-0.2.13-release-x64-linux"),
                            {"name": "byeol-wasm.zip", "browser_download_url": "x"},
                            {"name": "byeol-linux-x64.zip", "browser_download_url": "x"},
                            {"name": "notes.txt", "browser_download_url": "x"}]},
                {"draft": True, "assets": [self.makeZip("byeol-0.3.0-release-x64-linux")]},
                {"prerelease": True, "assets": [self.makeZip("byeol-0.3.1-release-x64-linux")]}]
        entries, skipped = self.collect(rels, listed=["byeol-0.2.13-release-x64-linux"])
        self.assertEqual(entries, [])
        self.assertEqual(skipped, [])

    def test_leavesOutZipsTheLauncherWouldRefuse(self):
        n = "byeol-0.2.13-release-x64-linux"
        cases = {
            "byeol-0.2.13-release-x64-win": {"other/toolchain.stela": manifest("0.2.13", "x64", "win")},
            "byeol-0.2.13-release-arm64-linux": {"byeol-0.2.13-release-arm64-linux/byeol": ""},
            "byeol-0.2.13-release-x64-macos": {
                "byeol-0.2.13-release-x64-macos/toolchain.stela": manifest("0.2.13", "arm64", "macos")},
        }
        assets = [self.makeZip(name, files) for name, files in cases.items()]
        bad = self.makeZip(n)
        bad["digest"] = "sha256:" + "0" * 64
        entries, skipped = self.collect([{"assets": assets + [bad]}])
        self.assertEqual(entries, [])
        why = dict(skipped)
        self.assertIn("top folders", why["byeol-0.2.13-release-x64-win.zip"])
        self.assertEqual(why["byeol-0.2.13-release-arm64-linux.zip"], "no toolchain.stela")
        self.assertIn("arch", why["byeol-0.2.13-release-x64-macos.zip"])
        self.assertIn("differs from github", why[n + ".zip"])

    def test_acceptsCrlfManifests(self):
        n = "byeol-0.2.13-release-x64-win"
        a = self.makeZip(n, {f"{n}/toolchain.stela": manifest("0.2.13", "x64", "win").replace("\n", "\r\n")})
        entries, skipped = self.collect([{"assets": [a]}])
        self.assertEqual(skipped, [])
        self.assertEqual([e["name"] for e in entries], [n])

    def test_acceptsAssetsWithoutDigest(self):
        a = self.makeZip("byeol-0.2.13-release-x64-linux")
        a["digest"] = None
        entries, _ = self.collect([{"assets": [a]}])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["sha256"], ut.sha256Of(self.served[a["browser_download_url"]]))

    def test_appendKeepsExistingLines(self):
        e = {"name": "byeol-0.2.13-release-x64-linux", "ver": "0.2.13", "channel": "release",
             "arch": "x64", "os": "linux", "url": "u", "sha256": "s"}
        first = ut.appendEntries("", [e])
        self.assertTrue(first.startswith("schemaVer := 1\ntoolchains := {\n    def\n"))
        self.assertTrue(first.endswith("}\n"))
        e2 = dict(e, name="byeol-0.2.14-release-x64-linux", ver="0.2.14")
        second = ut.appendEntries(first, [e2])
        self.assertTrue(second.startswith(first[:-2]))
        self.assertEqual(ut.listedNames(second), {e["name"], e2["name"]})
        self.assertLess(second.index("0.2.13"), second.index("0.2.14"))


if __name__ == "__main__":
    unittest.main()
