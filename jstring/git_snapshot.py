"""Read selected, unfiltered blobs from local commits without a checkout."""
from __future__ import annotations

import math
import os
import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_BLOB_BATCH_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class GitPair:
    base_id: str | None
    head_id: str
    before: dict[str, bytes]
    after: dict[str, bytes]


def validate_path(path: str) -> str:
    """Use one canonical spelling in Git, match records and evaluator keys."""
    if (not isinstance(path, str) or not path or "\\" in path or ":" in path
            or _CONTROL.search(path)
            or any(part.lower() in {"", ".", "..", ".git"} for part in path.split("/"))):
        raise ValueError("expected a repository-relative path with '/' separators")
    path.encode("utf-8")
    return path


def _batches(paths: list[str]) -> Iterator[list[str]]:
    # Leave room for Git's own arguments and quoting on Windows.
    batch, size = [], 0
    for path in paths:
        length = len(path.encode("utf-8")) + path.count('"') + 3
        if batch and size + length > 16_384:
            yield batch
            batch, size = [], 0
        batch.append(path)
        size += length
    if batch:
        yield batch


class _Git:
    def __init__(self, repo: Path, timeout: float):
        self.repo = repo
        self.deadline = monotonic() + timeout
        # Do not inherit a different Git directory, index or object database.
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
                        GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")

    def run(self, command: str, *args: str, data: bytes = b"") -> bytes:
        left = self.deadline - monotonic()
        if left <= 0:
            raise ValueError("Git snapshot timed out")
        try:
            return subprocess.run(
                ["git", "-C", self.repo, "--literal-pathspecs", command, *args],
                input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                check=True, timeout=left, env=self.env,
            ).stdout
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Git snapshot timed out") from exc
        except OSError as exc:
            raise ValueError(f"cannot run Git: {exc}") from exc
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"git {command} failed; check the repository and local revisions") from exc

    def commit(self, rev: str) -> str:
        if not isinstance(rev, str) or not rev or rev.startswith("-") or "\0" in rev:
            raise ValueError("invalid Git revision")
        oid = self.run("rev-parse", "--verify", "--end-of-options", rev + "^{commit}").strip()
        if not re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", oid):
            raise ValueError("expected a single Git commit")
        return oid.decode("ascii")

    def entries(self, commit: str, names: list[str]) -> Iterator[tuple[str, bytes, int]]:
        for batch in _batches(names):
            allowed = set(batch)
            listing = self.run("ls-tree", "--full-tree", "-l", "-z", commit, "--", *batch)
            for entry in listing.split(b"\0"):
                if not entry:
                    continue
                meta, name = entry.split(b"\t", 1)
                path = name.decode("utf-8")
                mode, kind, oid, size = meta.split()
                if path not in allowed or mode not in {b"100644", b"100755"} or kind != b"blob":
                    raise ValueError(f"expected an explicitly selected regular file: {path}")
                yield path, oid, int(size)

    def stream_blobs(self, sizes: dict[bytes, int]) -> dict[bytes, bytes]:
        """Read large snapshots one framed object at a time from one Git.

        Only one buffered group of short requests can be outstanding. The
        timer also covers blocked pipe reads on both POSIX and Windows.
        """
        from threading import Event, TIMEOUT_MAX, Timer
        if self.deadline <= monotonic():
            raise ValueError("Git snapshot timed out")
        expired = Event()
        try:
            with subprocess.Popen(["git", "-C", self.repo, "--literal-pathspecs", "cat-file", "--batch"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=self.env) as child:
                def stop():
                    expired.set()
                    if child.poll() is None:
                        child.kill()

                timer = Timer(min(TIMEOUT_MAX, max(0, self.deadline - monotonic())), stop)
                try:
                    timer.start()
                    result = _frames(child.stdin, child.stdout, sizes)
                    left = self.deadline - monotonic()
                    if left <= 0:
                        raise ValueError("Git snapshot timed out")
                    if child.wait(timeout=min(TIMEOUT_MAX, left)):
                        raise ValueError("git cat-file failed; check the repository and local revisions")
                finally:
                    timer.cancel()
                    if timer.ident is not None:
                        timer.join()
                    if child.poll() is None:
                        child.kill()
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Git snapshot timed out") from exc
        except (OSError, ValueError) as exc:
            if expired.is_set():
                raise ValueError("Git snapshot timed out") from exc
            if isinstance(exc, OSError):
                raise ValueError(f"cannot run Git: {exc}") from exc
            raise
        if expired.is_set() or self.deadline < monotonic():
            raise ValueError("Git snapshot timed out")
        return result

    def blobs(self, sizes: dict[bytes, int]) -> dict[bytes, bytes]:
        result = {}
        batch, total = [], 0
        for oid, size in sizes.items():
            if size < 0:
                raise ValueError("incomplete Git blob")
            header = oid + b" blob " + str(size).encode("ascii") + b"\n"
            length = len(header) + size + 1
            # A single large blob must travel intact, even above the target.
            if batch and total + length > _BLOB_BATCH_BYTES:
                self._read_blobs(batch, result)
                batch, total = [], 0
            batch.append((oid, header, size))
            total += length
        if batch:
            self._read_blobs(batch, result)
        return result

    def _read_blobs(self, batch: list[tuple[bytes, bytes, int]], result: dict[bytes, bytes]) -> None:
        # Keep the raw response local so it can be freed before the next run.
        payload = self.run("cat-file", "--batch", data=b"".join(oid + b"\n" for oid, _, _ in batch))
        pos = 0
        for oid, header, size in batch:
            start = pos + len(header)
            end = start + size
            if not payload.startswith(header, pos) or not payload.startswith(b"\n", end):
                raise ValueError("incomplete Git blob")
            result[oid] = payload[start:end]
            pos = end + 1
        if pos != len(payload):
            raise ValueError("incomplete Git blob")


def _frames(input_pipe, output_pipe, sizes):
    """Bound request writes to less than the 512-byte minimum PIPE_BUF."""
    from itertools import islice
    result = {}
    pending = iter(sizes.items())
    while group := list(islice(pending, 7)):
        for oid, size in group:
            if size < 0 or not re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", oid):
                raise ValueError("incomplete Git blob")
        input_pipe.write(b"".join(oid + b"\n" for oid, _ in group))
        input_pipe.flush()
        for oid, size in group:
            header = oid + b" blob " + str(size).encode("ascii") + b"\n"
            if output_pipe.read(len(header)) != header:
                raise ValueError("incomplete Git blob")
            body = output_pipe.read(size)
            if len(body) != size or output_pipe.read(1) != b"\n":
                raise ValueError("incomplete Git blob")
            result[oid] = body
    input_pipe.close()
    if output_pipe.read(1):
        raise ValueError("incomplete Git blob")
    return result


def read_pair(repo: Path, base: str | None, head: str, paths: Iterable[str], *,
              max_files: int, max_bytes: int, timeout: float) -> GitPair:
    """Compare exact commits. An absent base represents an empty snapshot.

    The file budget counts distinct paths, the byte budget includes both sides
    and the time budget (seconds) covers all Git commands together.
    """
    if (type(max_files) is not int or max_files <= 0 or type(max_bytes) is not int or max_bytes <= 0
            or type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("Git snapshot limits must be positive and finite")
    selected = set()
    for path in paths:
        selected.add(validate_path(path))
        if len(selected) > max_files:
            raise ValueError("Git snapshot file limit exceeded")
    if not selected:
        raise ValueError("no files selected")
    # An explicit directory alongside a child would make ls-tree list its siblings.
    names = sorted(selected, key=lambda path: path + "/")
    if any(b.startswith(a + "/") for a, b in zip(names, names[1:])):
        raise ValueError("cannot select a directory together with a child")

    git = _Git(repo, timeout)
    base_id = git.commit(base) if base is not None else None
    head_id = git.commit(head)
    before, after, sizes = {}, {}, {}
    for commit, side in ((base_id, before), (head_id, after)):
        if commit is not None:
            for name, oid, size in git.entries(commit, names):
                max_bytes -= size
                if max_bytes < 0:
                    raise ValueError("Git snapshot byte limit exceeded")
                side[name] = oid
                sizes[oid] = size
    missing = selected.difference(before, after)
    if missing:
        raise ValueError(f"file absent from both snapshots: {min(missing)}")
    # Check the complete logical size first, then fetch each distinct blob once.
    # Keep the small-input path free of reader threads and large temporary
    # buffers. At the batch boundary frame headers would need another run.
    blobs = git.stream_blobs(sizes) if sum(sizes.values()) >= _BLOB_BATCH_BYTES else git.blobs(sizes)
    return GitPair(base_id, head_id, {k: blobs[v] for k, v in before.items()},
                   {k: blobs[v] for k, v in after.items()})
