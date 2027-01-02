"""Hand labels for structural paths after receiving a brush status.

An assignment prefixed by 'new' declares a local. Tuples give an if test,
the true arm and the false arm. The common call is written literally.
"""


def cards():
    receive = "new code = tone(x)"
    stop = ("return",)
    return {
        "calibration": [
            ("ignore-tone", "present", ("tone(x)",)),
            ("replace-tone", "present", (receive, "code = 1", ("code == 1", stop, ()))),
            ("early-border", "present", (receive, ("x < 2", stop, ()), ("code != 0", stop, ()))),
            ("single-arm", "present", (receive, ("x > 0", (("code < 0", stop, ()),), ()))),
            ("test-tone", "absent", (receive, ("code == 0", stop, ()))),
            ("test-copy", "absent", (receive, "new tag = code", ("tag > 1", stop, ()))),
            ("retain-copy", "absent", (receive, "new tag = code", "code = 2",
                                       ("tag != 0", stop, ()))),
            ("test-first", "absent", (receive, ("code <= 1", stop, ()), "code = 3")),
            ("send-ink", "unknown", (receive, "ink(code)")),
            ("offset-tone", "unknown", (receive, "new tag = code - code", ("tag == 0", stop, ()))),
        ],
        "heldout": [
            ("wrong-copy", "present", (receive, "new tag = code", "tag = 3",
                                       ("tag > 0", stop, ()))),
            ("lose-one-arm", "present", (receive, ("x != 1", ("code = 0",), ()),
                                         ("code >= 1", stop, ()))),
            ("nested-exit", "present", (receive, "new tag = code",
                                        ("x > 0", (("x == 2", stop, ()),), ()),
                                        ("tag <= 0", stop, ()))),
            ("split-copies", "present", (receive, "new tag = code",
                                         ("x < 1", ("tag = 2",), ("code = 2",)),
                                         ("code == 0", stop, ()))),
            ("relay-copy", "absent", (receive, "new tag = code", "new note = tag",
                                      "tag = 0", ("note >= 0", stop, ()))),
            ("two-tests", "absent", (receive, "new tag = code",
                                     ("x == 0", (("tag != 1", stop, ()),),
                                      (("code < 2", stop, ()),)))),
            ("restore-tone", "absent", (receive, "new tag = code", "code = 0",
                                        "code = tag", ("code > 0", stop, ()))),
            ("keep-original", "absent", (receive, "new tag = code",
                                         ("x > 1", ("tag = 2",), ("tag = 3",)),
                                         ("tag == 2", (("code == 1", stop, ()),), ()),
                                         ("code < 0", stop, ()))),
            ("send-copy", "unknown", (receive, "new tag = code", "wash(tag)")),
            ("combine-chip", "unknown", (receive, "new tag = code", "tag = tag - x",
                                         ("tag > 1", stop, ()))),
        ],
    }
