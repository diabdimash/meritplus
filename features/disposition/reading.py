"""
The per-record reads both disposition reports make, made several at once.

Both reports read every inspection's detail one after another, and the
Transocean one then read the riser behind every inspection -- once per
inspection, so a joint inspected four times was asked for four times. Every
one of those is an independent wait on Merit, which is the shape the
client's `spread` exists for.

What comes back is in the order asked, so the workbooks are built from
exactly the same lists in exactly the same order as before; only the waiting
overlaps. tests/test_disposition_golden.py holds both workbooks cell for cell
to that.
"""
from typing import Callable, Dict, Iterable, List, Optional

#: Records asked for per round. Several rounds of the client's six at once,
#: so the progress line moves while a long report reads, without a redraw
#: per record.
LOT = 24


def details(api, inspection_ids: List[str],
            progress: Optional[Callable[[int, int], None]] = None
            ) -> List[Optional[Dict]]:
    """
    Every inspection's getInspection body, None where it could not be had,
    in the order of `inspection_ids`.
    """
    found: List[Optional[Dict]] = []
    for at in range(0, len(inspection_ids), LOT):
        lot = inspection_ids[at:at + LOT]
        found.extend(api.spread(
            [lambda one=one: api.get_inspection_detail(one) for one in lot]))
        if progress:
            progress(len(found), len(inspection_ids))
    return found


def risers(api, riser_ids: Iterable[str]) -> Dict[str, Optional[Dict]]:
    """
    Each riser once, however many inspections name it, keyed by id in the
    order first named. None where getRiser gave nothing.
    """
    unique = list(dict.fromkeys(one for one in riser_ids if one))
    found = api.spread([lambda one=one: api.get_riser_info(one)
                        for one in unique])
    return dict(zip(unique, found))
