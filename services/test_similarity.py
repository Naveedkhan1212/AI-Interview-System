"""Tests for the key-point similarity helper (no real AI model is ever loaded)."""
from unittest import mock

from django.test import SimpleTestCase

from . import similarity
from .similarity import (
    LexicalEmbedder, cosine, get_embedder, key_point_coverage, split_into_windows, tokens,
)


class StubEmbedder:
    """Understands three ideas: 'index', 'plan', 'cache'. Stands in for the real model."""
    name, semantic, threshold = "stub", True, 0.5

    def embed(self, texts):
        return [[float(word in text.lower()) for word in ("index", "plan", "cache")] for text in texts]


class TokenAndCosineTests(SimpleTestCase):
    def test_tokens_drop_filler_words_and_endings(self):
        self.assertEqual(tokens("The Indexes are speeding up queries"), ["index", "speed", "up", "query"])

    def test_cosine_for_lists_and_dictionaries(self):
        self.assertAlmostEqual(cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(cosine([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(cosine({"a": 1}, {"a": 2}), 1.0)
        self.assertAlmostEqual(cosine({"a": 1}, {"b": 1}), 0.0)

    def test_empty_vectors_give_zero_not_an_error(self):
        self.assertEqual(cosine([0, 0], [1, 1]), 0.0)
        self.assertEqual(cosine({}, {"a": 1}), 0.0)


class LexicalEmbedderTests(SimpleTestCase):
    def similarity(self, a, b):
        x, y = LexicalEmbedder().embed([a, b])
        return cosine(x, y)

    def test_same_words_are_close_and_different_words_are_not(self):
        self.assertAlmostEqual(self.similarity("add an index", "add an index"), 1.0)
        self.assertEqual(self.similarity("add an index", "hiking mountains"), 0.0)

    def test_endings_are_ignored(self):
        self.assertGreater(self.similarity("create indexes", "an index was created"), 0.3)
        self.assertAlmostEqual(self.similarity("slow queries", "a slow query"), 1.0)

    def test_it_is_honest_that_it_is_not_semantic(self):
        self.assertFalse(LexicalEmbedder.semantic)


class WindowTests(SimpleTestCase):
    def test_sentences_and_neighbour_pairs(self):
        windows = split_into_windows("First idea here. Second idea here! Third one?")
        self.assertEqual(windows[:3], ["First idea here.", "Second idea here!", "Third one?"])
        self.assertIn("First idea here. Second idea here!", windows)

    def test_new_lines_and_arabic_punctuation_split_sentences(self):
        self.assertEqual(split_into_windows("one line\nanother line")[:2], ["one line", "another line"])
        self.assertEqual(split_into_windows("ما هو الفهرس؟ هو بنية بيانات")[:2], ["ما هو الفهرس؟", "هو بنية بيانات"])

    def test_tiny_fragments_and_long_texts_are_limited(self):
        self.assertEqual(split_into_windows("a. b. c."), [])
        self.assertLessEqual(len(split_into_windows(". ".join(f"sentence number {i}" for i in range(100)))), 40)


class CoverageTests(SimpleTestCase):
    def test_with_a_semantic_stub(self):
        coverage = key_point_coverage("I add an index and read the query plan.", ["index", "query plan", "cache"], StubEmbedder())
        self.assertEqual(coverage.covered, [True, True, False])
        self.assertAlmostEqual(coverage.fraction, 2 / 3)
        self.assertEqual((coverage.method, coverage.semantic), ("stub", True))

    def test_a_point_spread_over_two_sentences_is_found(self):
        coverage = key_point_coverage("First I look at things. Then the plan.", ["plan"], StubEmbedder())
        self.assertTrue(coverage.covered[0])

    def test_with_word_overlap(self):
        points = ["create indexes on filtered columns", "read the query plan"]
        coverage = key_point_coverage("I would create an index on the filtered column.", points, LexicalEmbedder())
        self.assertEqual(coverage.covered, [True, False])
        self.assertFalse(coverage.semantic)

    def test_empty_answer_or_no_key_points(self):
        self.assertEqual(key_point_coverage("", ["index"], StubEmbedder()).covered, [False])
        self.assertEqual(key_point_coverage("An answer here.", [], StubEmbedder()).covered, [])
        self.assertEqual(key_point_coverage("", [], StubEmbedder()).fraction, 0.0)


class GetEmbedderTests(SimpleTestCase):
    def setUp(self):
        get_embedder.cache_clear()
        self.addCleanup(get_embedder.cache_clear)

    def test_switched_off_means_word_overlap_and_no_model_is_touched(self):
        with mock.patch.object(similarity, "SentenceTransformerEmbedder") as model:
            embedder = get_embedder("some-model", False)
        model.assert_not_called()
        self.assertIsInstance(embedder, LexicalEmbedder)
        self.assertIn("switched off", embedder.fallback_reason)

    def test_missing_package_falls_back(self):
        with mock.patch.object(similarity, "SentenceTransformerEmbedder", side_effect=ImportError("no sentence_transformers")), \
                self.assertLogs("services.similarity", level="WARNING"):
            embedder = get_embedder("some-model", True)
        self.assertIsInstance(embedder, LexicalEmbedder)
        self.assertIn("no sentence_transformers", embedder.fallback_reason)

    def test_any_loading_problem_falls_back_instead_of_crashing(self):
        for error in (OSError("no internet"), MemoryError("out of memory"), RuntimeError("broken model")):
            get_embedder.cache_clear()
            with mock.patch.object(similarity, "SentenceTransformerEmbedder", side_effect=error), \
                    self.assertLogs("services.similarity", level="WARNING"):
                self.assertIsInstance(get_embedder("some-model", True), LexicalEmbedder)

    def test_a_working_model_is_used_and_cached(self):
        with mock.patch.object(similarity, "SentenceTransformerEmbedder", return_value=StubEmbedder()) as model:
            first = get_embedder("some-model", True)
            second = get_embedder("some-model", True)
        self.assertIs(first, second)
        self.assertIsInstance(first, StubEmbedder)
        model.assert_called_once_with("some-model")
