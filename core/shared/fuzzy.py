# shared/fuzzy.py

from typing import Any, Callable, Iterable, List, Union

from rapidfuzz import fuzz

FUZZY_THRESHOLD = 70

GetterType = Union[str, Callable[[Any], Any]]


def _extract(item: Any, getter: GetterType) -> Any:
    try:
        if callable(getter):
            return getter(item)
        if isinstance(item, dict):
            return item.get(getter)
        return getattr(item, getter, None)
    except Exception:
        return None


def fuzzy_match(query: Any, candidate: Any, threshold: int = FUZZY_THRESHOLD) -> bool:
    if query is None or candidate is None:
        return False
    q = str(query).strip().lower()
    c = str(candidate).strip().lower()
    if not q or not c:
        return False
    if q in c:
        return True
    return fuzz.WRatio(q, c) >= threshold


def fuzzy_filter(
    items: Iterable,
    query: Any,
    getters: List[GetterType],
    threshold: int = FUZZY_THRESHOLD,
) -> List:
    if query is None:
        return list(items)
    q = str(query).strip()
    if not q:
        return list(items)
    result = []
    for item in items:
        for getter in getters:
            candidate = _extract(item, getter)
            if fuzzy_match(q, candidate, threshold):
                result.append(item)
                break
    return result