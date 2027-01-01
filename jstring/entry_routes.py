"""A replayable bounded reverse search from an occurrence to a named entry."""
from .argument_sources import _at
from .decision_errors import Exhausted


def explore(paths,origin,entry):
    # Stop on the first entry in breadth-first order. Absence requires
    # closing the entire visited subgraph, including disconnected cycles.
    frames,indices,queue = [],{},[]
    def put(pair,depth):
        if pair not in indices:
            if depth>paths.depth or len(frames)>=64:
                raise Exhausted("entry use graph limit exceeded")
            paths.function(pair)
            indices[pair] = len(frames)
            frames.append(dict(declaration=_at(*pair),parents=[],closed=False))
            queue.append((pair,depth))
        return indices[pair]

    put(origin,0)
    for i,(pair,depth) in enumerate(queue):
        if pair==entry:
            return frames,depth
        incoming = paths.parents(pair)
        paths.work -= len(incoming)+1
        if paths.work<0:
            raise Exhausted("entry use work limit exceeded")
        for edge in incoming:
            parent = put((edge.file,edge.owner),depth+1)
            frames[i]["parents"].append(dict(frame=parent,site=_at(edge.file,edge.site)))
        frames[i]["closed"] = True
    return frames,None


def replay(frames,site,entry,hops,scope=None):
    """Check every declaration, parent position, discovery order and closure."""
    from .review_inputs import _member,_site
    from .review_queue import _clear
    if (type(frames) is not list or not 1<=len(frames)<=64 or not _site(entry) or not _site(site)
            or hops is not None and (type(hops) is not int or not 0<=hops<=8)):
        return False
    if scope is not None and (not _site(scope) or not _member(scope,entry)):
        return False
    seen,points = set(),[]
    for row in frames:
        if (not _clear(row) or not _site(row.get("declaration")) or type(row.get("closed")) is not bool
                or type(row.get("parents")) is not list or len(row["parents"])>128):
            return False
        point = row["declaration"]
        key = point["file"],point["byteOffset"]["start"]
        if key in seen or scope is not None and not _member(scope,point):
            return False
        seen.add(key)
        points.append(point)
    if not _member(points[0],site):
        return False
    depths,ended,links = [0],False,0
    for i,row in enumerate(frames):
        if i>=len(depths) or depths[i]>8:
            return False
        if points[i]==entry:
            if ended or depths[i]!=hops:
                return False
            ended = True
        elif (points[i]["file"]==entry["file"] and
              points[i]["byteOffset"]["start"]==entry["byteOffset"]["start"]):
            return False
        if row["closed"]==ended or ended and row["parents"]:
            return False
        links += len(row["parents"])
        if links>128:
            return False
        for edge in row["parents"]:
            if not _clear(edge):
                return False
            k = edge.get("frame")
            if (type(k) is not int or not 0<=k<len(frames) or k>len(depths)
                    or not _member(points[k],edge.get("site"))):
                return False
            if k==len(depths):
                depths.append(depths[i]+1)
    return ended==(hops is not None)
