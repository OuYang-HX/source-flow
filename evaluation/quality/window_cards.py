"""Joint positions of drawing events. Only input designs and rendering are shared."""

from .drawing_schedules import FILES, build, exhaustive, hand


_ORDER = ("before", "inside", "after", "unobserved")


def _inputs():
    # Preserve designs() numbering and layout before filtering by the end anchor.
    for lang in FILES:
        for n, (initial, left, right, choice, _) in enumerate(hand()):
            yield ("calibration", lang, f"manual-{n}", initial, left, right, choice,
                   n % 2 == 1, n % 3 == 0)
    languages = tuple(FILES)
    for n, (group, initial, left, right, choice) in enumerate(exhaustive()):
        yield ("held", languages[n % len(languages)], f"enum-{group}-{n}",
               initial, left, right, choice, (n // 10) % 2 == 1, (n // 20) % 2 == 1)


def _histories(lanes, owners, word=()):
    """Visit every maximal history, even when different prefixes reach the same cell."""
    terminal = True
    for lane, actions in enumerate(lanes, 1):
        cursor = word.count(lane)
        if cursor == len(actions):
            continue
        action = actions[cursor]
        updated = list(owners)
        if action > 0:
            if owners[action - 1]:
                continue
            updated[action - 1] = lane
        elif action < 0:
            if owners[-action - 1] != lane:
                raise ValueError("invalid return in drawing")
            updated[-action - 1] = 0
        terminal = False
        yield from _histories(lanes, updated, word + (lane,))
    if terminal:
        yield word


def _labels(lanes, initial, start, end, peer):
    seen = set()
    later = earlier = False
    for word in _histories(lanes, initial):
        west = [i for i, lane in enumerate(word) if lane == 1]
        east = [i for i, lane in enumerate(word) if lane == 2]
        if peer >= len(east):
            seen.add("unobserved")
            continue
        position = east[peer]
        # The first marginal comparison can succeed even if the end is never reached.
        later |= start < len(west) and west[start] < position
        if end >= len(west):
            seen.add("unobserved")
            continue
        earlier |= position < west[end]
        if position < west[start]:
            seen.add("before")
        elif position < west[end]:
            seen.add("inside")
        else:
            seen.add("after")
    return [region for region in _ORDER if region in seen], later and earlier


def cards():
    """Yield one card per (original query id, zero-based start) from hand and exhaustive."""
    for split, lang, key, initial, left, right, choice, separate, statement in _inputs():
        if len(left) + len(right) > 10:
            continue
        end, peer = choice[0] - 1, choice[1] - 1
        for start in range(end):
            lanes = left, right
            query, _ = build(lang, lanes, choice, separate, statement)
            query["contract"]["initial"] = list(initial)
            query.update(id=f"{lang}/{key}", lang=lang)
            regions, marginal = _labels(lanes, initial, start, end, peer)
            yield dict(query=query, start=start, regions=regions, marginal=marginal, split=split)


def verify(card, schedule):
    """Replay a maximal list of lane numbers without consulting labels or enumeration."""
    query = card["query"]
    contract = query["contract"]
    lanes = contract["lanes"]
    if type(schedule) is not list or len(schedule) > sum(map(len, lanes)):
        raise ValueError("invalid schedule")
    end, peer = (
        next(i for i, row in enumerate(rows)
             if (row["start"], row["end"]) == (site["start"], site["end"]))
        for rows, site in zip(lanes, (query["target"], contract["peer"]), strict=True)
    )
    start = card["start"]
    if type(start) is not int or not 0 <= start < end:
        raise ValueError("invalid start")
    held = [{k for k, owner in enumerate(contract["initial"], 1) if owner == lane}
            for lane in (1, 2)]
    progress = [0, 0]
    west_at_peer = None

    def enabled(side):
        if progress[side] == len(lanes[side]):
            return False
        move = lanes[side][progress[side]]["action"]
        if move < 0:
            return -move in held[side]
        return move == 0 or (move not in held[0] and move not in held[1])

    for lane in schedule:
        if type(lane) is not int or lane not in (1, 2) or not enabled(lane - 1):
            raise ValueError("illegal step")
        side = lane - 1
        action = lanes[side][progress[side]]["action"]
        if action > 0:
            held[side].add(action)
        elif action < 0:
            held[side].remove(-action)
        if side == 1 and progress[1] == peer:
            west_at_peer = progress[0]
        progress[side] += 1
    if enabled(0) or enabled(1):
        raise ValueError("nonmaximal schedule")
    if west_at_peer is None or progress[0] <= end:
        region = "unobserved"
    elif west_at_peer <= start:
        region = "before"
    elif west_at_peer <= end:
        region = "inside"
    else:
        region = "after"
    return region, progress
