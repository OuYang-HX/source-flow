package ui;

final class Row {
    int width;
}

final class Panel {
    static int columns() {
        return Layout.width(3, 1, false, 0);
    }

    static Row preview() {
        Row original = new Row();
        Row spare = new Row();
        Row shown = Layout.choose(original, spare, true);
        Layout.resize(shown);
        return original;
    }
}
