"""The fingerprint of IoT-DH version 3: is the CSV used on Kaggle the one the authors published? (asked for on 16/12/2026)

    python v3_fingerprint.py <folder with the Kaggle CSV> <out folder> [--url URL] [--archive FILE]

1. SHA-256, size and number of lines of the CSV on Kaggle.
2. The published archive (IoT-DH Dataset.7z) is downloaded from Zenodo 23955766. Its MD5 is compared with the one Zenodo publishes
   and its SHA-256 with the one Mendeley publishes: when both agree, the two sites hold one file.
3. The CSV inside the archive is read as a stream: the same three values. When the two CSV differ, they are read side by
   side and the differing lines are counted (first with the line endings taken off). No row is printed or saved.
Writes v3_fingerprint.json. Nothing is trained, nothing is changed.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from itertools import zip_longest
from pathlib import Path

PUBLISHED = {"size": 977248731, "md5 (Zenodo 23955766)": "fe97468bfe47ad838cddcf527caf991c",
             "sha256 (Mendeley 8dns3xbckv, version 3)": "10eeda34084cadd4fad0a613a51766d751c35f834a925537e7413379a728eb9e"}
URL = "https://zenodo.org/records/23955766/files/IoT-DH%20Dataset.7z?download=1"
BLOCK = 1 << 22


def measure(stream, *kinds) -> dict:
    """Size, lines and the asked fingerprints of a stream, read once."""
    h, size, lines, last = {k: hashlib.new(k) for k in kinds}, 0, 0, b""
    while b := stream.read(BLOCK):
        for x in h.values():
            x.update(b)
        size, lines, last = size + len(b), lines + b.count(b"\n"), b[-1:]
    return {"size": size, "lines": lines + (last not in (b"", b"\n")), **{k: x.hexdigest() for k, x in h.items()}}


def seven_zip() -> str:
    tool = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz") or shutil.which("7zr")
    if not tool:
        subprocess.run("apt-get -qq update && apt-get -qq install -y p7zip-full", shell=True, capture_output=True)
        tool = shutil.which("7z") or shutil.which("7za")
    if not tool:
        sys.exit("7z is not on this machine and could not be installed")
    return tool


class Inside:
    """The CSV of the archive as a stream; a fault of 7z is never taken for the end of the file."""
    def __init__(self, tool, archive, name):
        self.p = subprocess.Popen([tool, "x", "-so", "-bd", str(archive), name], stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, bufsize=BLOCK)

    def __enter__(self):
        return self.p.stdout

    def __exit__(self, kind, *_):
        if kind:
            self.p.kill()
        elif self.p.wait():
            sys.exit(f"7z stopped with code {self.p.returncode}: the archive was not read to its end")


def names(tool, archive) -> list:
    out = subprocess.run([tool, "l", "-slt", "-ba", str(archive)], capture_output=True, text=True, check=True).stdout
    return [x[7:].strip() for x in out.splitlines() if x.startswith("Path = ") and x.lower().strip().endswith(".csv")]


def compare(one, two) -> dict:
    """Line by line, in order, without the line endings."""
    n = different = 0
    first, strip = [], lambda x: None if x is None else x.rstrip(b"\r\n")
    for a, b in zip_longest(one, two):
        n += 1
        if a != b and strip(a) != strip(b):
            different += 1
            first += [n] if len(first) < 10 else []
    return {"lines_read": n, "different_lines": different, "first_different_lines": first}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("kaggle")
    p.add_argument("out")
    p.add_argument("--url", default=URL)
    p.add_argument("--archive", default="/tmp/iotdh_v3.7z")
    a = p.parse_args()
    found = sorted(Path(a.kaggle).rglob("IoT-DH Dataset.csv"))
    if len(found) != 1:
        sys.exit(f"one 'IoT-DH Dataset.csv' was expected under {a.kaggle}; found {len(found)}")
    res = {"kaggle_csv": {"path": str(found[0])}, "published": PUBLISHED}
    with open(found[0], "rb") as f:
        res["kaggle_csv"].update(measure(f, "sha256"))
    print("kaggle csv", json.dumps(res["kaggle_csv"]), flush=True)
    subprocess.run(["curl", "-sSL", "--fail", "--retry", "8", "--retry-delay", "10", "-C", "-", "-o", a.archive, a.url], check=True)
    with open(a.archive, "rb") as f:
        got = measure(f, "md5", "sha256")
    got.pop("lines")
    res["archive"] = {"from": a.url, **got}
    res["archive_is_the_one_on_zenodo"] = got["md5"] == PUBLISHED["md5 (Zenodo 23955766)"]
    res["archive_is_the_one_on_mendeley"] = got["sha256"] == PUBLISHED["sha256 (Mendeley 8dns3xbckv, version 3)"]
    print("archive", json.dumps(res["archive"]), flush=True)
    tool = seven_zip()
    inside = names(tool, a.archive)
    if len(inside) != 1:
        sys.exit(f"one CSV was expected in the archive; found {inside}")
    with Inside(tool, a.archive, inside[0]) as s:
        res["published_csv"] = {"name": inside[0], **measure(s, "sha256")}
    res["same_csv"] = res["published_csv"]["sha256"] == res["kaggle_csv"]["sha256"]
    if not res["same_csv"]:
        with open(found[0], "rb", buffering=BLOCK) as f, Inside(tool, a.archive, inside[0]) as s:
            res["line_by_line"] = compare(f, s)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "v3_fingerprint.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
