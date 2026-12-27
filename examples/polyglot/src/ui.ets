const section: string = "今日"

@Entry
@Component
struct Page {
  @State subtitle: string = "可编辑"

  build() {
    Column() {
      Text(section + "简报")
      Text(this.subtitle)
    }
  }
}
