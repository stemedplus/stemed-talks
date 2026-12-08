"""Copied from stemedplus/stemed-groups (stemed_groups/tagging.py), with the two lists beside it. Keep in step.

Disciplines and topics for items that the boards have not tagged.

Disciplines come from stemedplus_disciplines.json, the list every STEMEd+ board shares; topics from
stemedplus_topics.json. Both files hold the matching words, so the rules live in one place.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def disciplines() -> list:
    return json.loads((ROOT / "stemedplus_disciplines.json").read_text(encoding="utf-8"))["disciplines"]


@lru_cache(maxsize=None)
def topics() -> list:
    return json.loads((ROOT / "stemedplus_topics.json").read_text(encoding="utf-8"))["topics"]


@lru_cache(maxsize=None)
def _discipline_rules() -> list:
    rules = []
    for d in disciplines():
        m = d.get("match") or {}
        words = re.compile(r"\b(?:" + m["terms"] + r")\b", re.I) if m.get("terms") else None
        acronyms = re.compile(r"\b(?:" + "|".join(map(re.escape, m["acronyms"])) + r")\b") if m.get("acronyms") else None
        rules.append((d["label"], words, acronyms))
    return rules


@lru_cache(maxsize=None)
def _learning_rule() -> tuple:
    rule = json.loads((ROOT / "stemedplus_topics.json").read_text(encoding="utf-8")).get("student_learning") or {}
    words = re.compile(r"\b(?:" + rule["match"]["terms"] + r")\b", re.I) if rule.get("match") else None
    return words, rule.get("categories") or {}


def _by_category(categories: dict, cats: dict) -> bool:
    return any(key in categories and (key == "grad_programs" or set(categories[key]) & set(values))
               for key, values in cats.items())


@lru_cache(maxsize=None)
def _topic_rules() -> list:
    return [(t["id"], re.compile(r"\b(?:" + t["match"]["terms"] + r")\b", re.I), t["categories"]) for t in topics()]


def discipline_labels_for(text: str) -> list:
    """The shared disciplines whose words appear in text ("Chemistry Education Research" -> ["Chemistry"])."""
    out = []
    for label, words, acronyms in _discipline_rules():
        if (words and words.search(text)) or (acronyms and acronyms.search(text)):
            out.append(label)
    return out


def topic_ids_for(text: str = "", categories: dict = None) -> list:
    """Topics for an item: from its board categories ({"funding.kinds": [...]}) or its words.

    Student learning is placed by setting: an item about student learning that has neither Formal nor
    Informal education already goes to Formal education (Informal when it matches Informal's words)."""
    categories = categories or {}
    out = []
    for tid, words, cats in _topic_rules():
        if _by_category(categories, cats) or (text and words.search(text)):
            out.append(tid)
    words, cats = _learning_rule()
    about_learning = _by_category(categories, cats) or bool(text and words and words.search(text))
    if about_learning and "formal_education" not in out and "informal_education" not in out:
        out.insert(0, "formal_education")
    return out
