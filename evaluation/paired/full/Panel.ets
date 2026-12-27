function title(x: boolean, y: boolean): string {
    let a: string;
    let b: string;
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
