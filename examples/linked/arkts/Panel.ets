import { TODAY as prefix, badge } from './labels'

@Component
struct Panel {
  @State suffix: string = '更新'

  build() {
    Column() {
      Text(badge(prefix + '简报'))
      Text(badge(this.suffix))
    }
  }
}
