package ui;

final class Layout {
    static int width(int columns, int gap, boolean compact, int reserved) {
        if (compact) {
            return columns * 2;
        }
        return columns * 2 + gap;
    }

    static Row choose(Row primary, Row spare, boolean linked) {
        if (linked) {
            return primary;
        }
        return spare;
    }

    static void resize(Row row) {
        row.width = 12;
    }
}
