"""What students answer in every experiment: the preparation questions and computed values with limited tries.

A computed value has a record ``{"tries", "passed", "last", "judgement"}``; it is closed once it passed or
its tries are used up.
"""
from __future__ import annotations

import math
from typing import Dict, List, Mapping, Optional, Sequence

from fr5desk.records import Session

Records = Dict[str, Dict[str, object]]


def quiz_payload(intro: Sequence[str], questions: Sequence[Mapping[str, object]], session: Optional[Session]) -> Dict[str, object]:
    stored = session.data.get("quiz") if session else None
    if stored and set(stored["answers"]) != {item["key"] for item in questions}:
        stored = None               # answered in an earlier version, which had other questions
    public = [{key: value for key, value in item.items() if key != "answer"} for item in questions]
    return {"intro": list(intro), "questions": public, "answers": stored["answers"] if stored else None,
            "solutions": {item["key"]: item["answer"] for item in questions} if stored else None,
            "correct": stored["correct"] if stored else None}


def submit_quiz(questions: Sequence[Mapping[str, object]], session: Session, answers: Mapping[str, str]) -> None:
    """The first thing a student does: with it the session begins."""
    missing = [item["key"] for item in questions if item["key"] not in answers]
    if missing:
        raise ValueError(f"还有 {len(missing)} 道预习题没有作答")
    session.begin()
    correct = sum(answers[item["key"]] == item["answer"] for item in questions)
    session.data["quiz"] = {"answers": {item["key"]: answers[item["key"]] for item in questions}, "correct": correct,
                            "total": len(questions)}
    session.event("quiz", answers=session.data["quiz"]["answers"], correct=correct)
    session.complete_step("prepare")


def _closed(record: Mapping[str, object], max_tries: int) -> bool:
    return bool(record.get("passed")) or int(record.get("tries", 0)) >= max_tries


def remaining(keys: Sequence[str], state: Records, max_tries: int) -> int:
    return sum(not _closed(state.get(key, {}), max_tries) for key in keys)


def shown(record: Mapping[str, object], max_tries: int) -> Dict[str, object]:
    return {"tries": record.get("tries", 0), "max_tries": max_tries, "passed": bool(record.get("passed")),
            "last": record.get("last"), "judgement": record.get("judgement")}


def accepted(sizes: Mapping[str, int], state: Records, values: Mapping[str, object], max_tries: int) -> Dict[str, List[float]]:
    """The submitted values that still count, as lists of numbers; ValueError when there is none or one is no good."""
    taken = {}
    for key, numbers in values.items():
        if key not in sizes:
            raise ValueError(f"没有计算项 {key}")
        if _closed(state.get(key, {}), max_tries):
            continue
        numbers = [float(value) for value in (numbers if isinstance(numbers, (list, tuple)) else [numbers])]
        if len(numbers) != sizes[key] or not all(map(math.isfinite, numbers)):
            raise ValueError(f"{key} 需要 {sizes[key]} 个数")
        taken[key] = numbers
    if not taken:
        raise ValueError("没有可以提交的数值（已合格或次数已用完）")
    return taken


def record(state: Records, key: str, values: Sequence[float], passed: bool, judgement: Optional[Mapping[str, object]] = None) -> None:
    entry = state.setdefault(key, {"tries": 0})
    entry.update(tries=int(entry.get("tries", 0)) + 1, passed=bool(passed), last=list(values),
                 judgement=dict(judgement) if judgement else None)
