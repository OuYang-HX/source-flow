"""Run selected unittest names with a bounded, one-line JSON report."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
import json
import os
from time import perf_counter
import traceback
import unittest


class Result(unittest.TestResult):
    def __init__(self, log):
        super().__init__()
        self.log = log
        self.counts = dict(failures=0, errors=0, skipped=0, unexpected_successes=0)
        self.modules = Counter()
        self.details = []

    def startTest(self, test):
        super().startTest(test)
        self.started = perf_counter()
        if self.log:
            print(test.id(), file=self.log)

    def stopTest(self, test):
        self.modules[type(test).__module__] += perf_counter() - self.started
        super().stopTest(test)

    def record(self, kind, test, err=None):
        self.counts[kind] += 1
        if self.log:
            print(kind, test.id(), file=self.log)
            if err:
                traceback.print_exception(*err, file=self.log)
        if len(self.details) < 5:
            tail = "".join(traceback.format_exception_only(*err[:2])).strip() if err else kind
            self.details.append(dict(id=test.id()[:200], tail=tail[-240:]))

    def addFailure(self, test, err):
        self.record("failures", test, err)

    def addError(self, test, err):
        self.record("errors", test, err)

    def addUnexpectedSuccess(self, test):
        self.record("unexpected_successes", test)

    def addSubTest(self, test, subtest, err):
        if err:
            kind = "failures" if issubclass(err[0], test.failureException) else "errors"
            self.record(kind, subtest, err)

    def addSkip(self, test, reason):
        self.counts["skipped"] += 1
        if self.log:
            print("skipped", test.id(), reason, file=self.log)

    def addExpectedFailure(self, test, err):
        if self.log:
            print("expected failure", test.id(), file=self.log)
            traceback.print_exception(*err, file=self.log)

    def wasSuccessful(self):
        return self.testsRun > 0 and not self.details


def select(names):
    loader = unittest.TestLoader()
    if not names:
        return loader.discover("tests")
    suite = unittest.TestSuite()
    for name in names:
        group = loader.loadTestsFromName(name)
        if not group.countTestCases():
            raise ValueError(f"No tests in {name}")
        suite.addTest(group)
    return suite


@contextmanager
def capture(path):
    with ExitStack() as stack:
        output = stack.enter_context(open(
            path or os.devnull, "x" if path else "w", encoding="utf-8",
            errors="backslashreplace", opener=lambda name, flags: os.open(name, flags, 0o600)))
        # Also silence inherited descriptors in child processes when run as a CLI.
        if __name__ == "__main__":
            for fd in (1, 2):
                saved = os.dup(fd)
                stack.callback(os.close, saved)
                stack.callback(os.dup2, saved, fd)
                os.dup2(output.fileno(), fd)
        with redirect_stdout(output), redirect_stderr(output):
            yield output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--changed", nargs="+", metavar="PATH", help="suggest and run affected tests")
    parser.add_argument("--log", help="write full output to a new local file")
    args = parser.parse_args(argv)
    if sum((args.all, bool(args.names), bool(args.changed))) != 1:
        parser.error("provide unittest names, --changed paths or --all exclusively")

    started = perf_counter()
    if args.changed:
        from evaluation.affected import suggest
        try:
            args.names = list(suggest(args.changed))
        except (OSError, ValueError, SyntaxError) as exc:
            parser.error(str(exc))
        if not args.names:
            parser.error("no affected test modules found")
    try:
        with capture(args.log) as output:
            result = Result(output if args.log else None)
            try:
                select(args.names).run(result)
                if not result.testsRun and not result.details:
                    raise ValueError("No tests ran")
            except Exception:
                if args.log:
                    traceback.print_exc()
                raise
    except Exception as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"[-240:]}))
        return 2

    report = dict(run=result.testsRun, **result.counts,
                  seconds=round(perf_counter() - started, 3),
                  slowest=[dict(module=name, seconds=round(seconds, 3))
                           for name, seconds in result.modules.most_common(5)])
    if result.details:
        report["details"] = result.details
    print(json.dumps(report, separators=(",", ":")))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
