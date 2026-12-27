#include <string>

std::string title(bool x, bool y) {
    std::string a;
    std::string b;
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
