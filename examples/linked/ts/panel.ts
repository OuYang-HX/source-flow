import { TODAY as prefix, badge } from './labels';
function draw(compact: boolean): void {
  const label = compact ? '简报' : '详情';
  caption(badge(prefix + label));
}
