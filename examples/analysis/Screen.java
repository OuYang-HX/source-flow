class Screen {
    int gridWidth(boolean compact) {
        return Layout.columns(compact) * 20;
    }

    boolean showLabel() {
        return true;
    }
}
