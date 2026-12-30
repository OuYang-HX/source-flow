"""Recompute the three recorded trials. This module never runs a timed test."""
from __future__ import annotations

from contextlib import nullcontext
import gzip
from hashlib import sha256
import json

from jstring.review_context import context_pages
from . import page_cost as pages, page_modes as modes, prepared_cost as series
from .replay import _check
from .scaling import HERE, benchmark_times, digest, read

ROOT = HERE / "results" / "prepared"
ENGINE = "3af1a27cd080c3a0c8d79b9cd3c3dfcc7d2511612c9258bf85fe9f37bb0ccefc"
HOSTS = ("linux-a", "linux-b", "windows")
SEED = "15108554cf925344ae657ba9162e811ffbaf65a790b080c3d1041e833d396904"
REF = "7a6ab9e7f853d8821eec577b9771623b1f9e1a756fc824ad5bed93ce79e87d97"
_JOIN = "d01f255f5f537b5ceed34e01dcbf255a599510f554be4051f62d92e039dd8a30"
_DRIVERS = ("a72c52b707809b21cca6170e45b5ff3b425dcbd3684d3230a123a03ffc708b5c",
            "84ff8feb5e2b7fe4d2584936e387d97e1fa7eb09aa382020e90c48c6c915cc0a")
_CLI = ("47275fdb4fdd336c1de094c8de2ca81bdea710cfc673377fd8c65368db5669d4",
        "9d0f04b5a3e648d354673fa837f140ef7703ac78481671af94b6b0010fdd962d",
        "f8135830b9a5d804de7fb832b88bf92a97ca4f483d6211c4a3daa0eb8344298e")


def baseline(folder=ROOT, *, live=False):
    path = folder / "seed0.json"
    reference = read(path)
    _check(digest(path) == SEED and series.digest(reference) == REF, "different review reference")
    _check(set(reference) == set(series.CELLS), "changed review scenarios")
    for name, record in reference.items():
        before, heads = series.corpus(name)
        _check(record["inputs"] == list(map(series.fingerprint, [before, *heads])), "changed inputs")
    if live:
        _check(reference == series.reference(), "changed review reports")
    return reference


def _review(raw, reference):
    records = [json.loads(line) for line in raw.splitlines()]
    _check(raw == b"".join((series.encode(r) + "\n").encode() for r in records), "damaged timings")
    for row in records:
        ordinary, shared = (row[k]["calls"] for k in "AB")
        _check(len(ordinary) == len(shared) == series.HEADS and
               [c["stats"] for c in ordinary] == [c["stats"] for c in shared],
               "different analysis counts")
    return series.audit(records, reference)


def _pages(raw, index):
    final = index == 2
    hashes = dict(join=_JOIN, spool=_CLI[index], driver=_DRIVERS[1 if final else 0],
                  context="36fdd36b0c707f262682c7b3e96d7e9cad1a50ab1eabbfad58b10081f887a7c8")
    if final:
        hashes["modes"] = "7190e78aad2abda823cad7e22343e85743e92a08885b5b7bbc5f0f5fbb7d0c87"
    with modes.protocol() if final else nullcontext():
        return pages.audit(raw, context_pages, hashes)


def timings(folder=ROOT):
    reference = baseline(folder)
    first, second, third = {}, {}, {}
    for host in HOSTS:
        raw = gzip.decompress((folder / f"{host}-pairs.jsonl.gz").read_bytes())
        tables = [_pages(read(folder / f"{host}-{k}.json"), i)
                  for i, k in enumerate(("pages", "final", "modes"))]
        expected = "win32" if host == "windows" else "linux"
        _check(all(t["system"] == expected and t["python"] == tables[0]["python"] for t in tables),
               "different environment")
        for group in zip(*(table["cases"] for table in tables), strict=True):
            _check(all(row["output"] == group[0]["output"] for row in group), "different page outputs")
        first[host] = dict(pairsSha256=sha256(raw).hexdigest(), review=_review(raw, reference), pages=tables[0])
        second[host], third[host] = tables[1:]
    return {"timings.json": first, "final.json": second, "modes.json": third}


def check(folder=ROOT, *, live=False):
    reference = baseline(folder, live=live)
    for name, data in timings(folder).items():
        _check(data == read(folder / name), "timing summary mismatch")
    pr = benchmark_times([read(folder / f"pr44-{arm}.json") for arm in "abcdefgh"])
    _check(pr == read(folder / "verification44.json")["pr"], "default PR summary mismatch")
    return dict(reference=series.digest(reference), pr=pr)
