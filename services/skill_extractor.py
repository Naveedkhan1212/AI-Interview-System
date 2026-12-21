"""
Finds skills in CV text with spaCy's PhraseMatcher.

Only spaCy's tokenizer is used (spacy.blank("en")), so no model download is needed.
For every skill we also record WHERE it was mentioned, which tells us how well
the CV supports it:
    demonstrated = used in Experience / Projects / Summary (or mentioned 3+ times)
    listed       = only named in a skills list, education or similar
"""
import functools
from dataclasses import dataclass, field

import spacy
from spacy.matcher import PhraseMatcher

from .cv_sections import split_sections
from .skills_data import EXACT_CASE_ONLY, NO_BARE_NAME, SKILLS

DEMONSTRATING_SECTIONS = {"experience", "projects", "summary"}

CATEGORY_OF = {name: category for category, skills in SKILLS.items() for name in skills}


def normalise_term(term):
    return " ".join(term.lower().split())


def _build_alias_map():
    mapping = {}
    for skills in SKILLS.values():
        for canonical, aliases in skills.items():
            for variant in [canonical, *aliases]:
                mapping[normalise_term(variant)] = canonical
    return mapping


ALIAS_TO_CANONICAL = _build_alias_map()


def canonicalize(raw_skill):
    """'ml' -> 'Machine Learning'. Returns None if the skill is not in the dictionary."""
    return ALIAS_TO_CANONICAL.get(normalise_term(raw_skill))


@dataclass
class SkillEvidence:
    name: str
    category: str
    mentions: int = 0
    sections: set = field(default_factory=set)

    @property
    def level(self):
        if self.sections & DEMONSTRATING_SECTIONS or self.mentions >= 3:
            return "demonstrated"
        return "listed"


@dataclass
class SkillAnalysis:
    skills: dict    # dictionary skills found: canonical name -> SkillEvidence
    custom: dict    # extra terms asked for by a job: normalised term -> SkillEvidence


@functools.lru_cache(maxsize=1)
def _nlp():
    return spacy.blank("en")


def _prep(text):
    # Replace separators with spaces WITHOUT changing the text length,
    # so "C/C++" becomes "C C++" and character positions stay correct.
    for char in "/\\|\u2022\u00b7\u25cf\u25aa":
        text = text.replace(char, " ")
    return text


@functools.lru_cache(maxsize=1)
def _dictionary_matchers():
    nlp = _nlp()
    ignore_case = PhraseMatcher(nlp.vocab, attr="LOWER")
    exact_case = PhraseMatcher(nlp.vocab, attr="ORTH")
    for skills in SKILLS.values():
        for canonical, aliases in skills.items():
            if canonical not in NO_BARE_NAME:
                target = exact_case if canonical in EXACT_CASE_ONLY else ignore_case
                target.add(canonical, [nlp.make_doc(_prep(canonical))])
            if aliases:
                ignore_case.add(canonical, [nlp.make_doc(_prep(a)) for a in aliases])
    return ignore_case, exact_case


def _custom_matcher(terms):
    nlp = _nlp()
    matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
    for term in terms:
        matcher.add("custom:" + normalise_term(term), [nlp.make_doc(_prep(term))])
    return matcher


def analyze_skills(text, extra_terms=()):
    """
    Finds every dictionary skill in `text`, plus any `extra_terms` (skills a job asks for
    that are not in our dictionary). Returns a SkillAnalysis.
    """
    nlp = _nlp()
    doc = nlp.make_doc(_prep(text))
    sections = split_sections(text)

    raw_matches = []  # (start_char, end_char, key)
    matchers = list(_dictionary_matchers())
    if extra_terms:
        matchers.append(_custom_matcher(extra_terms))
    for matcher in matchers:
        for match_id, start, end in matcher(doc):
            last = doc[end - 1]
            raw_matches.append((doc[start].idx, last.idx + len(last), nlp.vocab.strings[match_id]))

    # When matches overlap, keep the longest one ("C++" wins over "C").
    raw_matches.sort(key=lambda m: (m[0], -(m[1] - m[0])))
    result = SkillAnalysis(skills={}, custom={})
    last_end = -1
    for start, end, key in raw_matches:
        if start < last_end:
            continue
        last_end = end
        if key.startswith("custom:"):
            bucket, name, category = result.custom, key[len("custom:"):], "Other"
        else:
            bucket, name, category = result.skills, key, CATEGORY_OF[key]
        evidence = bucket.setdefault(name, SkillEvidence(name=name, category=category))
        evidence.mentions += 1
        evidence.sections.add(sections.kind_at(start))
    return result
