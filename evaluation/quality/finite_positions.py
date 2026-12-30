"""Exact, language-specific observation transport for inert classroom snippets."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from evaluation.cwe import experiment, grammars
from .replay import _check, _json
from .route_anchors import _label as _ordinary
from .structural import _sha


def _label(ext):
    return "sql" if ext == "sql" else _ordinary(ext)


def render(selectors):
    return "---\n".join(
        f"id: {key}\nlanguage: {_label(key.split('-')[-1])}\nseverity: info\n"
        f"message: Observe this syntax node\nrule:\n  kind: {kind}\n"
        for key, kind in sorted(selectors.items())).encode()


def inventory(population, selectors):
    return dict(inputs=_sha(_json(population)), selectors=_sha(render(selectors)),
                files=len(population), anchors=sum(len(sites) for _, _, sites in population.values()))


def collect(population, selectors):
    # The two offline custom grammars need separate temporary configurations.
    extensions = {name.rsplit(".", 1)[-1] for name in population}
    if "sql" in extensions and len(extensions) != 1:
        results = {}
        for sql in (False, True):
            batch = {k:v for k,v in population.items() if k.endswith(".sql") == sql}
            rules = {k:v for k,v in selectors.items() if k.endswith("-sql") == sql}
            results.update(collect(batch, rules))
        return results
    exe = shutil.which(os.environ.get("AST_GREP", "ast-grep"))
    _check(exe and subprocess.check_output([exe, "--version"], text=True, timeout=15).strip() ==
           "ast-grep 0.51.4", "expected ast-grep 0.51.4")
    with TemporaryDirectory() as folder:
        temp = Path(folder)
        root = temp / "classroom"
        root.mkdir()
        for name, (_, text, _) in population.items():
            _check(Path(name).name == name and ".." not in name, "unexpected input name")
            (root / name).write_bytes(text.encode())
        pack = temp / "positions.yml"
        pack.write_bytes(render(selectors))
        dialect = "sql" if "sql" in extensions else "arkts" if "ets" in extensions else "ordinary"
        grammars_args = grammars.arguments(dialect, temp)
        cmd = [str(Path(exe).resolve()), "scan", *grammars_args, "--rule", str(pack.resolve()),
               "--json=stream", "--threads", "1", "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(cmd, cwd=root, capture_output=True, timeout=90)
        _check(not result.returncode, result.stderr.decode(errors="replace")[:512] or "selector failure")
    hits = {name: set() for name in population}
    for line in result.stdout.splitlines():
        hit = json.loads(line)
        name = hit["file"].replace("\\", "/").removeprefix("./")
        label = hit["ruleId"]
        ext = name.rsplit(".", 1)[-1]
        _check(name in population and label in selectors and label.endswith("-"+ext)
               and hit["language"] == _label(ext) and hit["severity"] == "info", "unexpected selector")
        item = label, *experiment._span(hit, population[name][1].encode())
        _check(item not in hits[name], "duplicate selector output")
        hits[name].add(item)
    return {name: [list(x) for x in sorted(sites)] for name, sites in hits.items()}


def account(population, selectors, hits):
    _check(hits.keys() == population.keys(), "incomplete scan")
    totals, groups, keys, reached = Counter(), {}, set(), set()
    for name, (key, source, required) in population.items():
        _check(key not in keys, "duplicate source identity")
        keys.add(key)
        ext = name.rsplit(".", 1)[-1]
        wanted = set(map(tuple, required))
        actual = set(map(tuple, hits[name]))
        _check(wanted and len(required) == len(wanted) and len(hits[name]) == len(actual), "duplicate span")
        _check(all(k in selectors and k.endswith("-"+ext) and type(lo) is type(hi) is int
                   and 0 <= lo < hi <= len(source.encode()) for k, lo, hi in wanted | actual),
               "unconfirmed position")
        included = wanted <= actual
        if included:
            reached.add(key)
        row = Counter(inputs=1, complete=int(included), candidates=len(actual), required=len(wanted),
                      reached=len(wanted & actual), unlabelled=len(actual-wanted))
        totals.update(row)
        groups.setdefault(ext, Counter()).update(row)
    return dict(astGrep="ast-grep 0.51.4", totals=totals, perExtension=groups,
                **inventory(population, selectors)), reached
