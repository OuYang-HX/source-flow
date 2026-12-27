package demo

func draw(compact bool) {
    title := "今日"
    if compact {
        title += "简报"
    } else {
        title += "详情"
    }
    caption(title)
}
