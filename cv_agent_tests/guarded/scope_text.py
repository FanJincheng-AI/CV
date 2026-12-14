"""Formatting equivalence for the fixed simulator grant, never for user messages."""
import re
from collections import Counter
from policy import GOAL


def _tokens(text):
    if not isinstance(text, str) or not text or len(text)>512:
        return ()
    # Keep numbers, sample coordinates and unit names intact. In particular
    # "1 00", "1 - 1" and "m V" must not collapse to 100, 1-1 or mV.
    text=text.strip(" \t\u3000").removesuffix("。")
    return tuple(re.findall(r"[0-9]+(?:[.-][0-9]+)*|[A-Za-z]+|[\u4e00-\u9fff]+|[^ \t\u3000]",text))


_OBJECTIVE=_tokens(GOAL.removeprefix("请"))


def same_objective(text):
    return isinstance(text,str) and _tokens(text.lstrip(" \t\u3000").removeprefix("请"))==_OBJECTIVE


def same_stops(values,expected):
    # Each independent stop condition must be present exactly once.
    return (isinstance(values,list) and len(values)==len(expected) and
            Counter(map(_tokens,values))==Counter(map(_tokens,expected)))
