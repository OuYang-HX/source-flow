"""Check the hand labels on drawing cards without parsing the rendered sources."""
from unittest import TestCase

from evaluation.quality import branch_inventory_study as study
from evaluation.quality.split_handle_cases import _If


def draw(card, mode, flag, side):
    due, owner, marked, bindings = {}, [], set(), {}
    lost, peak = False, 0

    def walk(steps):
        nonlocal lost, peak
        for step in steps:
            if isinstance(step, _If):
                name, op, zero = step.test.split()
                assert zero == "0" and op in ("==", "!=")
                condition = {"flag":flag, "side":side}[name] == 0
                walk(step.yes if condition == (op == "==") else step.no)
                continue
            target, sep, expr = step.rpartition(" = ")
            name, _, arg = expr.rstrip(")").partition("(")
            if sep:
                if name in ("issue","mix"):
                    index = len(owner)
                    owner.append(name)
                    due[index] = int(arg)
                    peak = max(peak,sum(due.values()))
                else:
                    index = bindings[name]
                bindings[target] = index
                lost |= bool(set(due) - set(bindings.values()))
            elif card.helper and name == card.helper[0]:
                walk(tuple(s.replace("("+card.helper[1]+")","("+arg+")") for s in card.helper[2]))
            elif name in ("retire","drain"):
                due.pop(bindings[arg])
            elif name == "color":
                marked.add(bindings[arg])
            elif name == "wipe":
                marked.discard(bindings[arg])
            else:
                raise ValueError("unmodelled drawing")
    walk(card.steps)
    x = bindings["x"]
    return {"double-release": x not in due, "released-use": x not in due,
            "uncleared-release": x in marked, "lost-reference":lost, "peak-cost":peak>10,
            "outstanding-end":bool(due), "wrong-family": owner[x] == "mix"}[mode]


class Inventory(TestCase):
    def test_inventory(self):
        self.assertEqual(len(study.tasks()), 840)

    def test_four_independent_rows(self):
        groups = study.branch_token_cards.cards() | study.branch_studio_cards.cards()
        for (model,_), cards in groups.items():
            for card in cards:
                with self.subTest(name=card.family):
                    if card.expected == "unknown":
                        with self.assertRaises((KeyError, ValueError)):
                            for i in range(4):
                                draw(card, model, *divmod(i,2))
                    else:
                        self.assertEqual(tuple(draw(card,model,*divmod(i,2)) for i in range(4)),card.states)
