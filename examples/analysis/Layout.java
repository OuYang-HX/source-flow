class Layout {
    static int columns(boolean compact) {
        int base = 4;
        int wide = base * 2;
        if (compact) {
            return base;
        }
        return wide;
    }
}
