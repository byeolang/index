#!/usr/bin/env python3
"""Append byeol releases that toolchains.stela doesn't list yet.

Temporary: to be rewritten in byeol once it can do this.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
import zipfile

REPO = "byeolang/byeol"
NAME = re.compile(r"^byeol-(\d+\.\d+\.\d+)-(release|stable)-(x64|arm64)-(linux|macos|win)$")
HEADER = "schemaVer := 1\ntoolchains := {\n"


def listedNames(text):
    return set(re.findall(r'^\s*name := "([^"]+)"', text, re.M))


def toBlock(e):
    return (f'    def\n'
            f'        name := "{e["name"]}"\n'
            f'        ver := {e["ver"]}\n'
            f'        channel := "{e["channel"]}"\n'
            f'        arch := "{e["arch"]}"\n'
            f'        os := "{e["os"]}"\n'
            f'        url := "{e["url"]}"\n'
            f'        sha256 := "{e["sha256"]}"\n')


def appendEntries(text, entries):
    blocks = "".join(toBlock(e) for e in entries)
    if not text:
        return HEADER + blocks + "}\n"
    # the array closes at the file's last `}`; CI adds to its end so existing lines never move.
    end = text.rstrip().rfind("}")
    if end < 0:
        raise ValueError("toolchains.stela has no closing `}`")
    return text[:end] + blocks + text[end:]


def sha256Of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def checkZip(path, name, ver, arch, os_):
    """Returns why the zip can't be listed, or None when the launcher would install it."""
    try:
        with zipfile.ZipFile(path) as z:
            tops = {n.split("/", 1)[0] for n in z.namelist()}
            if tops != {name}:
                return f"top folders are {sorted(tops)}, not only {name}"
            try:
                # zips built on windows check out the template with crlf; the launcher reads both.
                manifest = z.read(f"{name}/toolchain.stela").decode().replace("\r\n", "\n")
            except KeyError:
                return "no toolchain.stela"
    except zipfile.BadZipFile:
        return "not a zip"
    header = re.search(r"^def header\n((?:[ \t]+.*\n?)*)", manifest, re.M)
    if not header:
        return "toolchain.stela has no header"
    fields = dict(re.findall(r'^\s+(\w+) := "?([^"\n]*)"?\s*$', header.group(1), re.M))
    want = {"ver": ver, "arch": arch, "os": os_}
    wrong = [k for k, v in want.items() if fields.get(k) != v]
    if wrong:
        return f"toolchain.stela header differs in {', '.join(wrong)}"
    return None


def verKey(ver):
    return tuple(int(n) for n in ver.split("."))


def fetchJson(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as res:
        return json.load(res)


def download(url, path):
    with urllib.request.urlopen(url) as res, open(path, "wb") as out:
        while chunk := res.read(1 << 20):
            out.write(chunk)


def collect(releases, listed, workDir, downloadFn):
    """Returns (entries to add, [(asset, why skipped)])."""
    entries, skipped = [], []
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for asset in rel.get("assets", []):
            fileName = asset["name"]
            if not fileName.endswith(".zip"):
                continue
            name = fileName[:-len(".zip")]
            m = NAME.match(name)
            if not m or name in listed:
                continue
            ver, channel, arch, os_ = m.groups()
            path = os.path.join(workDir, fileName)
            downloadFn(asset["browser_download_url"], path)
            sha = sha256Of(path)
            digest = asset.get("digest") or ""
            if digest and digest != f"sha256:{sha}":
                skipped.append((fileName, f"sha256 {sha} differs from github's {digest}"))
                continue
            why = checkZip(path, name, ver, arch, os_)
            if why:
                skipped.append((fileName, why))
                continue
            entries.append({"name": name, "ver": ver, "channel": channel, "arch": arch, "os": os_,
                            "url": asset["browser_download_url"], "sha256": sha})
    entries.sort(key=lambda e: (verKey(e["ver"]), e["channel"], e["arch"], e["os"]))
    return entries, skipped


def report(entries, skipped):
    lines = []
    if entries:
        lines += ["Adds:", ""] + [f"- `{e['name']}` sha256 `{e['sha256']}`" for e in entries]
    if skipped:
        lines += ["", "Left out:", ""] + [f"- `{a}`: {why}" for a, why in skipped]
    return "\n".join(lines).strip() + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list", default="toolchains.stela", help="toolchains.stela to update")
    p.add_argument("--report", help="write a markdown summary here")
    p.add_argument("--dry-run", action="store_true", help="report only; leave the list as it is")
    args = p.parse_args(argv)

    text = ""
    if os.path.exists(args.list):
        with open(args.list) as f:
            text = f.read()
    releases = fetchJson(f"https://api.github.com/repos/{REPO}/releases?per_page=100")
    with tempfile.TemporaryDirectory() as work:
        entries, skipped = collect(releases, listedNames(text), work, download)
    summary = report(entries, skipped)
    print(summary, end="")
    if args.report:
        with open(args.report, "w") as f:
            f.write(summary)
    if entries and not args.dry_run:
        with open(args.list, "w") as f:
            f.write(appendEntries(text, entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
