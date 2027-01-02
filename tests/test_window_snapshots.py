"""The caption observation stays in place when only its cropping helper changes."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_window_evidence import FACT, OBS, OPTIONS, QUEUE


SNAPSHOT = dict(OPTIONS, helpers="snapshot")


def drawings():
    yield "art/Page.java", """package art;
class Page {
    static void draw() {
        String word = "rose";
        String title = Payload.crop(word, 4);
        emit(title);
    }
}""", "art/Payload.java", """package art;
class Payload {
    static String crop(String text, int n) { return text.substring(0, n); }
}"""
    yield "art/page.py", """from payload import crop
def draw():
    word = "rose"
    title = crop(word, 4)
    emit(title)
""", "art/payload.py", "def crop(text, n):\n    return text[:n]\n"
    for ext in ("js", "ts"):
        string, number, void = ("", "", "") if ext == "js" else (": string", ": number", ": void")
        yield f"art/page.{ext}", f"""import {{ crop }} from "./payload";
function draw(){void} {{
    const word = "rose";
    const title = crop(word, 4);
    emit(title);
}}""", f"art/payload.{ext}", f"""export function crop(text{string}, n{number}){string} {{
    return text.slice(0, n);
}}"""
    yield "art/page.go", """package art
func draw() {
    word := "rose"
    title := crop(word, 4)
    emit(title)
}
""", "art/payload.go", "package art\nfunc crop(text string, n int) string { return text[:n] }\n"
    yield "src/lib.rs", """mod payload;
fn draw() {
    let word = "rose";
    let title = payload::crop(word, 4);
    emit(title);
}
""", "src/payload.rs", "pub fn crop(text: &str, n: usize) -> &str { return &text[..n]; }"


def change(path, page, target, helper, replacement):
    before = {path: page.encode(), target: helper.encode()}
    after = {path: before[path]}
    if replacement is not None:
        after[target] = replacement.encode()
    return review(before, after, [], before_records=[record(path, page, OBS)],
                  after_changes=True, whole_match=True, facts=FACT, contract=SNAPSHOT)


class WindowSnapshots(TestCase):
    def check(self, report, expected):
        item, = report["items"]
        for side, outcome in (("before", "absent"), ("after", expected)):
            fact = item[side]["facts"][FACT]
            self.assertEqual(fact["comparison"], outcome, fact.get("reasons"))
            if outcome != "unknown":
                lengths = (fact["originalLength"], fact["resultLength"], fact["omittedUnits"])
                self.assertEqual(lengths, (4, 4, 0) if outcome == "absent" else (4, 3, 1))
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "absent")

    def test_helper_only_edit_preserves_or_shortens_caption(self):
        for path, page, target, helper in drawings():
            for delta, outcome in ((0, "absent"), (1, "present")):
                with self.subTest(path=path, delta=delta):
                    # The last n is the bound in the returned slice or substring.
                    head, tail = helper.rsplit("n", 1)
                    edited = head + f"n - {delta}" + tail
                    self.check(change(path, page, target, helper, edited), outcome)

    def test_missing_file_does_not_reuse_a_full_window(self):
        for example in drawings():
            with self.subTest(path=example[0]):
                self.check(change(*example, None), "unknown")

    def test_shadowed_python_import_stays_queued(self):
        path, page, target, helper = next(row for row in drawings() if row[0].endswith(".py"))
        shadowed = page.replace("    title =", "    crop = word\n    title =")
        report = review({path: page.encode(), target: helper.encode()},
                        {path: shadowed.encode(), target: helper.encode()},
                        [record(path, shadowed, OBS)], before_records=[record(path, page, OBS)],
                        whole_match=True, facts=FACT, contract=SNAPSHOT)
        self.check(report, "unknown")
