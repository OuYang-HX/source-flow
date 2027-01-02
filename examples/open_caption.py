"""Start from one captured argument without naming any entry point."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.word_review import FILE, scan_records
from jstring.review_plan import parse, review_rules
from jstring.review_queue import select


RULE = Path(__file__).with_suffix(".yml")
PLAN = parse(RULE.with_suffix(".json").read_bytes())
PANEL = b"""class Palette {
    static void paint(String title) { Canvas.emit(Labels.badge(title)); }
}
"""
OPEN = {
    FILE:PANEL,
    "Labels.java":b'class Labels { static String badge(String s) { return "plot-" + s; } }',
    "Board.java":b"""class Board {
    static void draw(String left, String right) { Palette.paint(right); }
}
""",
}
FIXED = {**OPEN,"Board.java":b"""class Board {
    static void draw() {
        String shade = "sky";
        Palette.paint("blue-" + shade);
    }
}
"""}
MISSING = {k:v for k,v in FIXED.items() if k!="Labels.java"}


def summarize(files,rows,plan=PLAN):
    group, = review_rules(None,files,rows,plan=plan)["groups"]
    report = group["report"]
    item, = report["items"]
    fact = item["after"]["facts"]["argument_language"]
    origins = [dict(file=r["site"]["file"],line=r["site"]["line"],index=r["index"])
               for r in fact.get("origins",())]
    answer = dict(comparison=fact["comparison"],origins=origins,variableMasks=fact.get("variableMasks"),
                  queued=bool(select(report,"argument-language")[0]))
    if "flags" in fact:
        answer.update({k:fact[k] for k in ("booleanMask","guardMasks","dataMasks")})
    return answer


def compare(rows):
    if len(rows)!=1:
        raise ValueError("expected one Canvas.emit capture")
    # Only the surrounding files change, so the captured byte range stays valid.
    return {k:summarize(v,rows) for k,v in (("fixed",FIXED),("open",OPEN),("missing",MISSING))}


def with_guards(rows):
    entry, = PLAN.values()
    key, = PLAN
    policy = dict(entry["contract"],conditions="linked")
    plan = {key:dict(entry,contract=policy)}
    board = OPEN["Board.java"].replace(b"Palette.paint(right);",
                                      b'if (right.equals("rose")) { Palette.paint(right); }')
    files = {**OPEN,"Board.java":board}
    more = {**files,"Board.java":board.replace(b'right.equals("rose")',
                                              b'right.equals("rose") || right.equals("blue")')}
    return dict(withoutConditions=summarize(files,rows),oneChoice=summarize(files,rows,plan),
                twoChoices=summarize(more,rows,plan))


def joined(rows):
    plan = parse(RULE.with_name("joined_caption.json").read_bytes())
    board = b"""class Board {
    static void draw(String right) {
        String first = "w";
        String second = "ave";
        if (right.equals("sea")) {
            first = "wa";
            second = "ve";
        }
        Palette.paint(first + second);
    }
}
"""
    files = {**OPEN,"Board.java":board}
    changed = {**files,"Board.java":board.replace(b'"ave"',b'"ide"')}
    return dict(sameAfterJoin=summarize(files,rows,plan),changesAtJoin=summarize(changed,rows,plan))


def flags(rows):
    plan = parse(RULE.with_name("flag_caption.json").read_bytes())
    board = b"""class Board {
    static void draw(boolean day, String title) {
        boolean ok = day && Colors.matches(title);
        String choice = "ink";
        if (ok) { choice = title; }
        Palette.paint(choice);
    }
}
"""
    colors = b'class Colors { static boolean matches(String s) { return s.equals("ink"); } }'
    files = {**OPEN,"Board.java":board,"Colors.java":colors}
    changed = {**files,"Colors.java":colors.replace(b'"ink"',b'"blue"')}
    return dict(fixedByFlag=summarize(files,rows,plan),changedByFlag=summarize(changed,rows,plan))


def run():
    with TemporaryDirectory() as folder:
        rows = scan_records(Path(folder),PANEL,RULE)
    return {**compare(rows),**with_guards(rows),**joined(rows),**flags(rows)}


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
