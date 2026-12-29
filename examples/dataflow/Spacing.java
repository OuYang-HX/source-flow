package ui;

final class Spacing {
    private static final int MINIMUM = 4;

    static int padding(int width) {
        if (width > MINIMUM) {
            if (width < 3) {
                return 9;
            }
            return width;
        }
        return MINIMUM;
    }
}
