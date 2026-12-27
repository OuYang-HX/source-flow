class Panel {
    String title(boolean x, boolean y) {
        String a;
        String b;
        if (x) {
            a = "组1";
        } else {
            a = "组2";
        }
        if (y) {
            b = "栏1";
        } else {
            b = "栏2";
        }
        return a + b;
    }
}
