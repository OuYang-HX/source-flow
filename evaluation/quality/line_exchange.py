"""Verify each reply arrives before the next query. The drawing sources stay inert."""
from hashlib import sha256
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from . import decide_examples as examples, wire_study
from .replay import _check, _json
from .scaling import read


def _readlines(pipe, output):
    for data in pipe:
        output.put(data)
    output.put(None)


def _pipe(command, cwd, rows, root):
    output = Queue()
    env = dict(os.environ, PYTHONPATH=str(root), PYTHONNOUSERSITE="1", PYTHONUNBUFFERED="")
    with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        reader = Thread(target=_readlines, args=(proc.stdout, output), daemon=True)
        reader.start()
        received = []
        try:
            for row in rows:
                proc.stdin.write(row.encode() + b"\n")
                proc.stdin.flush()
                reply = output.get(timeout=20)
                _check(reply and reply.endswith(b"\n"), "missing reply")
                received.append(reply)
            proc.stdin.close()
            _check(proc.wait(timeout=20) == 0 and output.get(timeout=20) is None, "extra output or bad exit")
        except Empty as exc:
            raise RuntimeError("no reply before the next request") from exc
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=20)
            reader.join(timeout=20)
            _check(not reader.is_alive(), "reader did not stop")
        return b"".join(received)


def observe():
    files, rows = examples.examples()
    expected, bad = examples.reference(files, rows)
    reasons = examples.validate(expected, bad)
    controls = read(wire_study.ROOT / "timings.json")
    streams = []
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory() as directory:
        for file, source in files.items():
            (Path(directory) / file).write_bytes(source)
        for size in examples.WINDOWS:
            cmd = [sys.executable, "-B", "-X", "utf8", "-m", "jstring", "decide", *files,
                   "--window", str(size), "--interactive"]
            result = _pipe(cmd, directory, rows, root)
            examples.compare(result.decode(), expected, bad)
            check = dict(rows=len(rows), inputBytes=sum(len(x.encode())+1 for x in rows),
                         outputBytes=len(result), source=sha256(("\n".join(rows) + "\n").encode()).hexdigest(),
                         answers=sha256(result).hexdigest())
            _check(all(_json(check) == _json(v["controls"][0]) for v in controls.values()),
                   "different stream from batch reference")
            streams.append(dict(window=size, **check))
    return dict(rows=len(rows), reasons=reasons, streams=streams)
