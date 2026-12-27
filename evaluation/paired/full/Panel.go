package menu

func title(x bool, y bool) string {
    var a string
    var b string
    if (x) {
        a = "组1"
    } else {
        a = "组2"
    }
    if (y) {
        b = "栏1"
    } else {
        b = "栏2"
    }
    return a + b
}
