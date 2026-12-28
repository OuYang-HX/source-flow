package ui;

final class Row {
    int width;
}

final class Layout {
    static int pad(int columns) {
        return columns + 1;
    }

    static int pad(int columns, int gap) {
        return columns + gap;
    }

    static void resize(Row row, int width) {
        row.width = width;
    }
}
