from labels import TODAY as prefix, badge


def draw(name):
    caption(badge(prefix + "简报"))
    caption(badge(name))
