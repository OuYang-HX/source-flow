mod labels;
use labels::TODAY;

fn caption(_text: &str) {}
fn draw() {
    caption(labels::label(TODAY));
}
