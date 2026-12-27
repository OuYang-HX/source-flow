class Panel {
    String title(int k) {
        String a;
        String b;
        if (k == 1) {
            a = "组1";
            b = "栏1";
        } else if (k == 2) {
            a = "组2";
            b = "栏2";
        } else {
            a = "组3";
            b = "栏3";
        }
        return a + b;
    }
}
