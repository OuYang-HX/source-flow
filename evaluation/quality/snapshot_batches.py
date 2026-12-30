"""Compare two trusted Git readers on local, generated text blobs."""
from __future__ import annotations

import argparse
import gc
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns
import tracemalloc
from types import ModuleType

_MIB = 1 << 20
# Path prefix, bytes per file, blob labels in each tree.
_CASES = {
    "small": (4096, "ab", "ac"),
    "single": (10 * _MIB, "d", "d"),
    "shared": (2 * _MIB, "efghefgh", "efghefgh"),
    "distinct": (2 * _MIB, "ijkl", "mnop"),
}
_MODES = ["ns"] * 6 + ["bytes"] * 2
_SIDES = ["before", "after"]


def _paths(case):
    return [f"{case}-{i}.txt" for i in range(len(_CASES[case][1]))]


def _fixture(root, deadline):
    repo = root / "drawings"
    repo.mkdir()
    empty = root / "empty"
    empty.mkdir()
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("GIT_", "SSH_"))}
    env.update(HOME=str(empty), USERPROFILE=str(empty), XDG_CONFIG_HOME=str(empty),
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="",
               GIT_AUTHOR_NAME="Drawing", GIT_COMMITTER_NAME="Drawing",
               GIT_AUTHOR_EMAIL="drawing@example.invalid", GIT_COMMITTER_EMAIL="drawing@example.invalid",
               GIT_AUTHOR_DATE="1700000000 +0000", GIT_COMMITTER_DATE="1700000000 +0000")

    def git(*args, data=b""):
        return subprocess.run(["git", "-c", "core.hooksPath=" + empty.as_posix(), *args],
                              cwd=repo, env=env, input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=True,
                              timeout=min(20, deadline - monotonic())).stdout.strip().decode("ascii")

    git("init", "-q", "--template=" + empty.as_posix(), "--object-format=sha1")
    # _Git intentionally removes GIT_* overrides. Persist local safeguards too.
    git("config", "core.hooksPath", empty.as_posix())
    git("config", "credential.helper", "")
    git("config", "protocol.allow", "never")
    blobs = {}
    commits = []
    for side in (1, 2):
        entries = []
        for case, spec in _CASES.items():
            for path, label in zip(_paths(case), spec[side], strict=True):
                if label not in blobs:
                    line = f"# draw circle {label} radius 7".encode().ljust(63) + b"\n"
                    blobs[label] = git("hash-object", "-w", "--stdin", data=line * (spec[0] // 64))
                entries.append(f"100644 blob {blobs[label]}\t{path}\n")
        tree = git("mktree", data="".join(sorted(entries)).encode())
        commits.append(git("commit-tree", tree, "-m", "drawing"))
    return repo, commits, env


def _digest(pair):
    digest = sha256()
    for revision, files in ((pair.base_id, pair.before), (pair.head_id, pair.after)):
        digest.update(revision.encode("ascii"))
        for path, body in sorted(files.items()):
            digest.update(path.encode() + b"\0" + len(body).to_bytes(8, "big"))
            digest.update(body)
    return digest.hexdigest()


def _worker(reader, repo, base, head, mode):
    # Execute only this trusted module's exact bytes. No package init or pyc.
    repo = Path(repo)
    if Path(reader).parent.name == "jstring":
        sys.path.insert(0, str(Path(reader).parent.parent))
    source = Path(reader).read_bytes()
    module = ModuleType("snapshot_reader")
    sys.modules[module.__name__] = module
    module.__file__ = reader
    exec(compile(source, reader, "exec"), module.__dict__)
    rows = {}
    for case in _CASES:
        paths = _paths(case)
        gc.collect()
        if mode == "bytes":
            tracemalloc.start()
        else:
            start = perf_counter_ns()
        pair = module.read_pair(repo, base, head, paths, max_files=8,
                                max_bytes=40 * _MIB, timeout=20)
        if mode == "bytes":
            live, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            value = peak - live
        else:
            value = perf_counter_ns() - start
        rows[case] = [value, _digest(pair)]
        del pair
    print(json.dumps({"reader": sha256(source).hexdigest(), "cases": rows}))


def _reader(path):
    if path.is_dir():
        path = path / "jstring" / "git_snapshot.py"
    return path.resolve(strict=True)


def measure(before: Path, after: Path):
    readers = dict(zip(_SIDES, map(_reader, (before, after)), strict=True))
    packet = {"readers": {k: sha256(p.read_bytes()).hexdigest() for k, p in readers.items()},
              "pairs": []}
    deadline = monotonic() + 300
    with TemporaryDirectory() as name:
        root = Path(name).resolve()
        repo, commits, env = _fixture(root, deadline)
        for i, mode in enumerate(_MODES):
            order = _SIDES[::-1] if i % 2 else _SIDES[:]
            sample = {"mode": mode, "order": order}
            for side in order:
                cmd = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--worker",
                       str(readers[side]), str(repo), *commits, mode]
                run = subprocess.run(cmd, cwd=root, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, check=True,
                                     timeout=min(90, deadline - monotonic()))
                sample[side] = json.loads(run.stdout)
            packet["pairs"].append(sample)
    summary(packet)
    return packet


def summary(packet):
    """Validate after a JSON round trip, including every repeated answer."""
    def require(ok):
        if not ok:
            raise ValueError("invalid snapshot measurements or inconsistent answers")

    require(set(packet) == {"readers", "pairs"})
    readers, pairs = packet["readers"], packet["pairs"]
    require(set(readers) == set(_SIDES) and len(pairs) == len(_MODES))
    for digest in readers.values():
        require(re.fullmatch("[0-9a-f]{64}", digest))
    answers = {}
    for i, sample in enumerate(pairs):
        require(set(sample) == {"mode", "order", "before", "after"})
        require(sample["mode"] == _MODES[i])
        require(sample["order"] == (_SIDES[::-1] if i % 2 else _SIDES))
        for side in _SIDES:
            run = sample[side]
            require(set(run) == {"reader", "cases"})
            require(run["reader"] == readers[side] and set(run["cases"]) == set(_CASES))
            for case, (value, digest) in run["cases"].items():
                require(type(value) is int and value > 0)
                require(re.fullmatch("[0-9a-f]{64}", digest))
                require(answers.setdefault(case, digest) == digest)
    result = {}
    for case, digest in answers.items():
        row = {"sha256": digest}
        for mode in ("ns", "bytes"):
            values = [(s["before"]["cases"][case][0], s["after"]["cases"][case][0])
                      for s in pairs if s["mode"] == mode]
            row[mode] = {"before": median(a for a, b in values),
                         "after": median(b for a, b in values),
                         "ratio": median(b / a for a, b in values)}
        result[case] = row
    return result


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        _worker(*sys.argv[2:])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("before", type=Path)
        parser.add_argument("after", type=Path)
        args = parser.parse_args()
        print(json.dumps(measure(args.before, args.after), sort_keys=True, separators=(",", ":")))
