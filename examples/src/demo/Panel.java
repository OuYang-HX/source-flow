package demo;

import text.Titles;
import static text.Titles.REPORT;

class Panel {
    static void caption(String title) {}

    void draw(String name, boolean compact) {
        String section = "收件";
        String label = section + "箱";
        caption(label);
        caption(Titles.brackets(label));
        caption(Titles.brackets(name));
        String edition = REPORT;
        String headline = Titles.brackets(edition);
        caption(headline);

        if (compact) label = "小窗";
        else label = "全屏";
        caption(label);
        String last = name;
        last = "退出";
        /* 同一行 👋 */ caption(last); caption(Titles.REGION);
    }
}
