import { TODAY, badge } from './labels.js';
function draw(name) {
  caption(badge(TODAY + '简报'));
  caption(badge(name));
}
