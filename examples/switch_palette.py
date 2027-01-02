"""Compare an unchanged argument after the caller changes one branch."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.linked_shade import BEFORE,FILE,RULE,compare,scan_records


BASE = {**BEFORE,
        "Ink.java":b"""class Ink {
    static int shift(int x) {
        switch (x) { case 6: return 9; default: return x + 1; }
    }
}
""",
        "Board.java":b"""class Board {
    static void draw(int tone) {
        if (tone < 0 || tone > 4) return;
        switch (tone) {
            case 2: tone = 4; break;
            case 3: tone += 2; break;
            default: break;
        }
        Palette.panel(tone);
    }
}
"""}
HEAD = {**BASE,"Board.java":BASE["Board.java"].replace(b"tone = 4; break;",b"tone = 4;")}


def run():
    with TemporaryDirectory() as folder:
        rows = scan_records(Path(folder),BASE[FILE],RULE)
    return compare(rows,BASE,HEAD)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
