"""Tests for the AI/NLP logic. These need no database."""
from datetime import date

from django.test import SimpleTestCase

from .cv_profile import extract_education, extract_experience
from .cv_sections import heading_kind, split_sections
from .job_matcher import compare_education, compare_experience, match_skills
from .skill_extractor import ALIAS_TO_CANONICAL, analyze_skills, canonicalize
from .skills_data import NO_BARE_NAME, SKILLS


def found(text, **kwargs):
    return analyze_skills(text, **kwargs).skills


class SkillDictionaryTests(SimpleTestCase):
    def test_no_name_or_alias_is_used_twice(self):
        variants = [v.lower() for skills in SKILLS.values() for name, aliases in skills.items() for v in [name, *aliases]]
        self.assertEqual(len(variants), len(set(variants)))
        self.assertEqual(len(variants), len(ALIAS_TO_CANONICAL))

    def test_every_name_and_alias_can_be_found_in_a_sentence(self):
        missing = []
        for skills in SKILLS.values():
            for canonical, aliases in skills.items():
                for variant in [canonical, *aliases]:
                    if variant == canonical and canonical in NO_BARE_NAME:
                        continue
                    if canonical not in found(f"Experience\nWorked with {variant} daily."):
                        missing.append((variant, canonical))
        self.assertEqual(missing, [])


class SkillExtractionTests(SimpleTestCase):
    def test_aliases_map_to_the_real_skill_name(self):
        result = found("Skills: ML, JS, sklearn, postgres, NLP, k8s")
        for name in ("Machine Learning", "JavaScript", "scikit-learn", "PostgreSQL", "Natural Language Processing", "Kubernetes"):
            self.assertIn(name, result)

    def test_capital_letters_do_not_matter(self):
        self.assertEqual(set(found("python AND pandas and SQL")), {"Python", "Pandas", "SQL"})

    def test_similar_names_are_not_confused(self):
        self.assertEqual(set(found("I know JavaScript and MySQL")), {"JavaScript", "MySQL"})

    def test_symbols_in_names(self):
        result = found("Skills: C++, C#, .NET, Node.js, CI/CD, Objective-C")
        for name in ("C++", "C#", ".NET", "Node.js", "CI/CD", "Objective-C"):
            self.assertIn(name, result)

    def test_slash_lists_give_both_skills(self):
        self.assertEqual(set(found("Languages: C/C++")), {"C", "C++"})
        self.assertEqual(set(found("Python/SQL")), {"Python", "SQL"})

    def test_ambiguous_words_need_exact_case(self):
        self.assertIn("R", found("Languages: R, Python"))
        self.assertNotIn("R", found("a letter r and the R&D team"))
        self.assertNotIn("Excel", found("I like to excel at teamwork"))
        self.assertIn("Excel", found("Advanced Excel and Word"))
        self.assertNotIn("Swift", found("swift delivery of results"))

    def test_go_needs_golang(self):
        self.assertNotIn("Go", found("Go to market strategy"))
        self.assertIn("Go", found("Backend services in Golang"))

    def test_text_in_other_languages_around_english_skills(self):
        self.assertEqual(set(found("الخبرة: عملت باستخدام Python و SQL")), {"Python", "SQL"})

    def test_custom_terms_for_skills_outside_the_dictionary(self):
        result = analyze_skills("Led Project Management for two teams", extra_terms=["project management", "Figma Plugins"])
        self.assertIn("project management", result.custom)
        self.assertNotIn("figma plugins", result.custom)

    def test_mentions_are_counted(self):
        self.assertEqual(found("Python, Python and more python")["Python"].mentions, 3)

    def test_empty_text(self):
        self.assertEqual(found(""), {})


class EvidenceTests(SimpleTestCase):
    def test_skill_only_in_skills_list_is_listed(self):
        self.assertEqual(found("Skills\nPython, SQL")["Python"].level, "listed")

    def test_skill_used_in_experience_is_demonstrated(self):
        text = "Skills\nPython\nExperience\nBuilt an API with Python."
        self.assertEqual(found(text)["Python"].level, "demonstrated")

    def test_skill_in_projects_or_summary_is_demonstrated(self):
        self.assertEqual(found("Projects\nA Django website")["Django"].level, "demonstrated")
        self.assertEqual(found("Summary\nExpert in Docker")["Docker"].level, "demonstrated")

    def test_education_mention_alone_is_only_listed(self):
        self.assertEqual(found("Education\nCourse in Machine Learning")["Machine Learning"].level, "listed")

    def test_three_mentions_count_as_demonstrated_even_without_sections(self):
        self.assertEqual(found("Python Python Python")["Python"].level, "demonstrated")
        self.assertEqual(found("Python")["Python"].level, "listed")


class SectionTests(SimpleTestCase):
    def test_headings_are_recognised(self):
        self.assertEqual(heading_kind("SKILLS"), "skills")
        self.assertEqual(heading_kind("Technical Skills:"), "skills")
        self.assertEqual(heading_kind("Work Experience"), "experience")
        self.assertEqual(heading_kind("Skills: Python, SQL, Docker and a very long list of other things"), "skills")
        self.assertIsNone(heading_kind("I have good experience in teaching"))
        self.assertIsNone(heading_kind(""))

    def test_split_and_lookup(self):
        text = "Name\nSkills\nPython\nExperience\nWorked"
        sections = split_sections(text)
        self.assertEqual(sections.kind_at(0), "header")
        self.assertEqual(sections.kind_at(text.index("Python")), "skills")
        self.assertEqual(sections.kind_at(text.index("Worked")), "experience")

    def test_text_without_headings_is_one_header_section(self):
        self.assertEqual(split_sections("Just some text").spans, [(0, 14, "header")])


class EducationTests(SimpleTestCase):
    def level(self, text):
        return extract_education(text)[0]

    def test_levels(self):
        self.assertEqual(self.level("Education\nBS Artificial Intelligence, 2024-2028"), "BACHELOR")
        self.assertEqual(self.level("Education\nBachelor of Science in Physics"), "BACHELOR")
        self.assertEqual(self.level("Education\nMSc Data Science"), "MASTER")
        self.assertEqual(self.level("Education\nMS in Computer Science"), "MASTER")
        self.assertEqual(self.level("Education\nPh.D. in Robotics"), "PHD")
        self.assertEqual(self.level("Education\nFSc Pre-Engineering"), "HIGH_SCHOOL")
        self.assertEqual(self.level("Education\nDiploma in IT"), "DIPLOMA")

    def test_highest_level_wins(self):
        self.assertEqual(self.level("Education\nBS Computer Science 2018\nMSc AI 2020\nFSc 2016"), "MASTER")

    def test_ms_office_is_not_a_degree(self):
        self.assertEqual(self.level("Skills\nMS Office, MS Word"), "")

    def test_education_section_is_preferred_but_whole_text_is_the_fallback(self):
        text = "BS Computer Science student\nSkills\nPython"
        self.assertEqual(self.level(text), "BACHELOR")
        self.assertEqual(self.level("Skills\nPython"), "")

    def test_entries_are_returned(self):
        level, entries = extract_education("Education\nBS AI, IMSciences, 2024-2028\nFSc, Islamia College")
        self.assertEqual(level, "BACHELOR")
        self.assertEqual(len(entries), 2)


class ExperienceTests(SimpleTestCase):
    TODAY = date(2026, 12, 5)

    def years(self, text):
        return extract_experience(text, today=self.TODAY)

    def test_stated_experience(self):
        self.assertEqual(self.years("Software engineer with 5+ years of experience"), (5.0, "stated"))
        self.assertEqual(self.years("3 years professional experience in data"), (3.0, "stated"))

    def test_year_ranges_in_experience_section(self):
        self.assertEqual(self.years("Experience\nDeveloper 2019 - 2021"), (2.0, "estimated"))

    def test_month_ranges(self):
        self.assertEqual(self.years("Experience\nIntern Jan 2023 - Jan 2024"), (1.0, "estimated"))

    def test_present_uses_todays_date(self):
        years, source = self.years("Experience\nEngineer Jan 2025 - Present")
        self.assertEqual(source, "estimated")
        self.assertAlmostEqual(years, 1.9, places=1)

    def test_overlapping_jobs_are_not_counted_twice(self):
        text = "Experience\nA Jan 2020 - Jan 2022\nB Jan 2021 - Jan 2023"
        self.assertEqual(self.years(text), (3.0, "estimated"))

    def test_study_years_are_not_work_experience(self):
        self.assertEqual(self.years("Education\nBS 2020 - 2024\nExperience\nNothing yet"), (None, ""))

    def test_nothing_found(self):
        self.assertEqual(self.years("Skills\nPython"), (None, ""))


class MatcherTests(SimpleTestCase):
    CV = "Skills\nPython, SQL\nExperience\nBuilt apps with Python and ML."

    def statuses(self, required, text=None):
        matches, score = match_skills(required, text or self.CV)
        return {m.name: m.status for m in matches}, score

    def test_matched_listed_and_missing(self):
        statuses, score = self.statuses(["Python", "SQL", "Kubernetes"])
        self.assertEqual(statuses, {"Python": "matched", "SQL": "listed", "Kubernetes": "missing"})
        self.assertEqual(score, 50)  # (1 + 0.5 + 0) / 3

    def test_job_aliases_are_understood(self):
        statuses, _ = self.statuses(["ML"])
        self.assertEqual(statuses, {"Machine Learning": "matched"})

    def test_duplicate_requirements_are_merged(self):
        statuses, _ = self.statuses(["ML", "Machine Learning", "machine learning"])
        self.assertEqual(len(statuses), 1)

    def test_skills_outside_the_dictionary_are_searched_as_text(self):
        statuses, _ = self.statuses(["Public Speaking"], "Experience\nGave Public Speaking workshops")
        self.assertEqual(statuses, {"Public Speaking": "matched"})
        statuses, _ = self.statuses(["Public Speaking"])
        self.assertEqual(statuses, {"Public Speaking": "missing"})

    def test_perfect_and_zero_scores(self):
        self.assertEqual(self.statuses(["Python"])[1], 100)
        self.assertEqual(self.statuses(["Rust", "Go"])[1], 0)

    def test_no_requirements(self):
        self.assertEqual(match_skills([], self.CV), ([], 0))

    def test_education_comparison(self):
        self.assertEqual(compare_education("BS in Computer Science", "BACHELOR")["status"], "meets")
        self.assertEqual(compare_education("Master's degree", "BACHELOR")["status"], "below")
        self.assertEqual(compare_education("Bachelor's or Master's", "BACHELOR")["status"], "meets")
        self.assertEqual(compare_education("BS in CS", "")["status"], "not_found")
        self.assertEqual(compare_education("", "BACHELOR")["status"], "not_specified")
        self.assertEqual(compare_education("Any relevant field", "BACHELOR")["status"], "not_specified")

    def test_experience_comparison(self):
        self.assertEqual(compare_experience(2, 3.5, "estimated")["status"], "meets")
        self.assertEqual(compare_experience(2, 1.0, "estimated")["status"], "below")
        self.assertEqual(compare_experience(2, None, "")["status"], "unknown")
        self.assertEqual(compare_experience(0, None, "")["status"], "not_required")
