package text;

public final class Titles {
    public static final String PREFIX = "今日";
    public static final String REPORT = PREFIX + "简报";
    public static final String REGION = System.getProperty("app.region");

    public static String brackets(String value) {
        return "【" + value + "】";
    }
}
