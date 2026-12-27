#include <string>
void caption(const std::string&);

void draw() {
    std::string title = "今日";
    title += "简报";
    caption(title);
}
