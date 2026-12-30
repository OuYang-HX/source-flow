package ui;

final class Panel {
    static void fixed() {
        int margin = 2;
        int columns = 1;
        columns = 3;
        drawWidth(Layout.pad(columns));
    }

    static void mirrored() {
        Row row = new Row();
        Row mirror = row;
        Layout.resize(mirror, 7);
        drawWidth(row.width);
    }

    static void saved(boolean compact) {
        int columns;
        if (compact) {
            columns = 3;
        } else {
            columns = 3;
        }
        int saved = columns;
        columns = 4;
        drawWidth(saved);
    }

    static void bounded(int size) {
        if (size < 1 || size > 8) return;
        drawWidth(size + 2);
    }

    private static void drawWidth(int width) {}
}
