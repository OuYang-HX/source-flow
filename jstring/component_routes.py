"""One reproducible call chain per reachable, explicitly declared terminal.

The global site mask of an entry row is a union across invocations. Walk
real argument states to recover witnesses. Never join two edges just
because the same site or enclosing routine appeared in the union.
"""
from .architecture import _require
from .component_paths import report
from .required_calls import _analyze, _Summary, _WORK
from .structure import position

_MAX_STEPS = 256


class _Routes(_Summary):
    def result(self, caller, check, assumption):
        data, rows, reached = super().result(caller, check, assumption)
        result = report(self.scope, self.targets, data, rows, reached)
        self.wanted = self.boundary
        self.by_target = dict.fromkeys(self.targets, 0)
        for index, (_, _, target) in enumerate(self.scope._edges):
            if target in self.targets:
                self.by_target[target] |= 1 << index
        self.routes, self.references, self.steps = {}, {}, 0
        # Increasing entry rows, then actual evaluation order.
        for row in rows:
            if self.memo[caller, row][0] & self.wanted:
                self.follow(caller, row, (), (row,))
        for target, member in zip(sorted(self.targets), result["members"], strict=True):
            found = self.routes.get(target)
            _require(bool(member["rows"]) == (found is not None), "incomplete route evidence")
            member["witness"] = found
        result.update(routeSites=[self.edge(i) for i in self.references], routeSteps=self.steps,
                      steps=_WORK-self.remaining)
        return result

    def edge(self, index):
        owner, node, target = self.scope._edges[index]
        return dict(position(node), file=owner[0], caller=self.scope._at(owner), target=self.scope._at(target))

    def follow(self, owner, row, prefix, inputs):
        # Only replay states in the checked, finite memo table. An
        # invocation that cannot add a new terminal needs no second walk.
        _, program = self.plans[owner]
        available = self.memo[owner, row][0]
        block = 0
        while available & self.wanted and program[block] is not None:
            self.spend()
            test, yes, no, calls = program[block]
            for index, target, columns in calls:
                self.spend(1 + len(columns))
                actual = sum(1 << i for i, col in enumerate(columns) if col & (1 << row))
                if target in self.targets:
                    if target in self.routes:
                        continue
                    steps = prefix + (index,)
                    self.steps += len(steps)
                    _require(self.steps <= _MAX_STEPS, "component route evidence limit exceeded")
                    self.spend(len(steps))
                    self.routes[target] = dict(
                        sites=[self.references.setdefault(k, len(self.references)) for k in steps],
                        inputRows=[*inputs, actual])
                    self.wanted &= ~self.by_target[target]
                elif self.memo[target, actual][0] & self.wanted:
                    self.follow(target, actual, prefix + (index,), inputs + (actual,))
            block = yes if test & (1 << row) else no


def describe(scope, caller, targets):
    assumption = "normal evaluation and return, designated targets are side-effect-free terminals"
    return _analyze(scope, caller, targets, "component-routes", assumption, analysis=_Routes)
