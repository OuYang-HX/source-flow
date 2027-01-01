"""Concrete classroom reference for paint, layer and show."""

from itertools import product


def _run(root, middle, leaf, x, y):
    verified = set()
    observations = []

    def walk(steps, env, level):
        def key(name):
            if name in env:
                return env[name]
            if name in ("0", "1", "2", "3", "4"):
                return int(name)
            raise ValueError

        for step in steps:
            if isinstance(step, tuple):
                guard, yes, no = step
                if len(guard) != 2 or guard[0] not in env or guard[1] not in "01":
                    raise ValueError
                arm = yes if (env[guard[0]] == 0) == (guard[1] == "0") else no
                if walk(arm, env, level):
                    return True
            elif step == "return":
                return True
            else:
                op, *args = step.split()
                # A return from a callee ends only that invocation. The next
                # statement still sees its changes to the same verified set.
                if op == "layer" and level == 0:
                    a, b = args
                    walk(middle, {"a": key(a), "b": key(b)}, 1)
                elif op == "show" and level == 1:
                    k, = args
                    walk(leaf, {"k": key(k)}, 2)
                elif op == "verify":
                    name, = args
                    verified.add(key(name))
                elif op == "revoke":
                    name, = args
                    verified.discard(key(name))
                elif op == "mark" and level == 2 and args == ["k"]:
                    observations.append(int(env["k"] in verified))
                else:
                    raise ValueError
        return False

    walk(root, {"x": x, "y": y}, 0)
    return observations


def oracle(root, middle, leaf):
    """Return the violation trace, state masks and visit counts in xy order."""
    states = [0] * 4
    visits = [None] * 4
    # Five and six represent distinct nonzero keys outside the literal range.
    for x, y in product(range(7), repeat=2):
        row = 2 * int(x != 0) + int(y != 0)
        try:
            observed = _run(root, middle, leaf, x, y)
        except ValueError:
            return "?", [], []
        if visits[row] is not None and visits[row] != len(observed):
            raise AssertionError("visit count changed within a zero-test row")
        visits[row] = len(observed)
        for state in observed:
            states[row] |= 1 << state
    return "".join(str(mask & 1) for mask in states), states, visits
