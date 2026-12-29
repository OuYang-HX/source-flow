"""Reproduce the Go package-name table from a pinned, local source archive.

Only frozen API path metadata, filenames, build comments and package clauses
are used. No member is unpacked to disk. No Go toolchain or network is needed.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import tarfile


RELEASE = "go1.27.0"
ARCHIVE_SHA256 = "7002403d7cc44529ef6d26f69a44818263395ead7c16c05a5808ae047ebeb0e5"
_START = "# BEGIN GENERATED PACKAGE NAMES\n"
_END = "# END GENERATED PACKAGE NAMES\n"
_CLAUSE = re.compile(rb"package[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]*;?[ \t]*(?://.*)?")
_API = re.compile(r"go/api/go1(?:\.\d+)?\.txt")
_SEGMENT = re.compile(r"[a-z][a-z0-9_]*")
_SKIP = {"cmd", "internal", "vendor", "testdata"}


def _package_path(member):
    if not member.startswith("go/src/") or not member.endswith(".go") or member.endswith("_test.go"):
        return None
    *segments, name = member.removeprefix("go/src/").split("/")
    if not segments or segments[0] == "builtin" or name.startswith((".", "_")):
        return None
    if any(part in _SKIP or not _SEGMENT.fullmatch(part) for part in segments):
        return None
    return "/".join(segments)


def _header(stream):
    """Return (declaration, ignored), stopping at the first non-comment line.

    Treat an unrecognized header as uncertain for the entire directory.
    An exact conventional ignore tag excludes a generator. Other conditions
    stay in the candidate set, even when mutually exclusive on a given host.
    """
    remaining = 64 * 1024
    inside = False
    modern, legacy = [], []
    first = True
    while remaining:
        raw = stream.readline(remaining + 1)
        if not raw or len(raw) > remaining:
            break
        remaining -= len(raw)
        if first:
            raw = raw.removeprefix(b"\xef\xbb\xbf")
            first = False
        line = raw.strip()
        while line:
            if inside:
                _, close, rest = line.partition(b"*/")
                inside = not close
                line = rest.lstrip()
            elif line.startswith(b"/*"):
                inside = True
                line = line[2:]
            elif line.startswith(b"//"):
                if line.startswith(b"//go:build "):
                    modern.append(line[11:].strip())
                if line.startswith(b"// +build "):
                    legacy.append(line[10:].strip())
                break
            else:
                clause = _CLAUSE.fullmatch(line)
                if not clause or len(modern) > 1:
                    return None, False
                return clause[1].decode("ascii"), (modern or legacy) == [b"ignore"]
    return None, False


def _stable(names):
    if len(names) == 1:
        name = next(iter(names))
        if name not in {None, "main", "_"}:
            return name
    return None


def _digest(names):
    rows = "".join(f"{path}\t{names[path]}\n" for path in sorted(names))
    return sha256(rows.encode("ascii")).hexdigest()


def collect(archive: Path):
    names, modules, api = defaultdict(set), set(), set()
    totals = Counter()
    with archive.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("source archive does not match the pinned Go release")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r|gz") as members:
            for member in members:
                if not member.isfile():
                    continue
                filename = member.name
                if _API.fullmatch(filename):
                    totals["apiFiles"] += 1
                    with members.extractfile(member) as stream:
                        for line in stream:
                            if line.startswith(b"pkg "):
                                api.add(line.partition(b",")[0].split()[1].decode("ascii"))
                    continue
                if filename.startswith("go/src/") and filename.endswith("/go.mod") and filename != "go/src/go.mod":
                    modules.add(filename[7:-7])
                    continue
                path = _package_path(filename)
                if path is None:
                    continue
                with members.extractfile(member) as stream:
                    name, ignored = _header(stream)
                if ignored:
                    totals["ignored"] += 1
                    continue
                totals["headers"] += 1
                names[path].add(name)

    table, uncertain = {}, []
    for path, options in sorted(names.items()):
        if any(path == module or path.startswith(module + "/") for module in modules):
            continue
        name = _stable(options)
        if name is None:
            uncertain.append(path)
        else:
            table[path] = name
    if not api or not api.issubset(table):
        raise ValueError("frozen Go API paths are not covered by confirmed package clauses")
    different = {p: n for p, n in table.items() if p.split("/")[-1] != n}
    return table, dict(totals, release=RELEASE, archiveSha256=ARCHIVE_SHA256, tableSha256=_digest(table),
                       packages=len(table), apiPaths=len(api), additional=sorted(set(table) - api),
                       uncertain=uncertain, different=different)


def render(template, table):
    if template.count(_START) != 1 or template.count(_END) != 1 or template.index(_START) > template.index(_END):
        raise ValueError("missing or ambiguous package table markers")
    lines = [
        "# Regenerate with evaluation.quality.go_packages and the verified source archive.",
        f'GO_RELEASE = "{RELEASE}"',
        f'SOURCE_SHA256 = "{ARCHIVE_SHA256}"',
        f'TABLE_SHA256 = "{_digest(table)}"',
        "_NAMES = MappingProxyType({",
    ]
    lines.extend(f'    "{path}": "{table[path]}",' for path in sorted(table))
    lines.append("})")
    return template.partition(_START)[0] + _START + "\n".join(lines) + "\n" + _END + template.partition(_END)[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=f"official {RELEASE}.src.tar.gz")
    parser.add_argument("--write", action="store_true", help="update only the delimited table in go_packages.py")
    args = parser.parse_args()
    table, report = collect(args.archive)
    target = Path(__file__).resolve().parents[2] / "jstring" / "go_packages.py"
    before = target.read_bytes()
    after = render(before.decode("utf-8"), table).encode("utf-8")
    if args.write and after != before:
        target.write_bytes(after)
    current = target.read_bytes() == after
    print(json.dumps(dict(report, matches=current), sort_keys=True, indent=2))
    if not current:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
