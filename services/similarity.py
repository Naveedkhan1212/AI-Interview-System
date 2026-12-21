"""
Measures how close a candidate's answer is to the key points of a strong answer.

Two ways to measure (the best available one is used):
  * SentenceTransformerEmbedder: a small local AI model that understands MEANING, so "an index speeds up
    lookups" matches "indexes make queries faster". It is downloaded once, then works offline.
  * LexicalEmbedder: a simple word-overlap method that needs nothing installed. It is the safety net
    when the model cannot be loaded.

This is only a SUPPORTING signal. The LLM still judges whether the answer is correct; this checks, with
independent maths, which key points the answer actually touches.
"""
import functools
import logging
import math
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_STOP_WORDS = frozenset(
    "a an the and or of to in on for with is are was were be been it this that as at by from your you i we they their "
    "can could would should will do does did not no my me our so if then than also very just".split()
)


def _stem(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"          # queries -> query
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text):
    return [_stem(w) for w in re.findall(r"\w+", text.lower()) if w not in _STOP_WORDS and len(w) > 1]


def cosine(u, v):
    """Cosine similarity of two vectors (lists of numbers, or {word: count} dictionaries)."""
    if isinstance(u, dict):
        dot = sum(count * v.get(word, 0) for word, count in u.items())
        norm_u = math.sqrt(sum(c * c for c in u.values()))
        norm_v = math.sqrt(sum(c * c for c in v.values()))
    else:
        dot = sum(a * b for a, b in zip(u, v))
        norm_u = math.sqrt(sum(a * a for a in u))
        norm_v = math.sqrt(sum(b * b for b in v))
    return dot / (norm_u * norm_v) if norm_u and norm_v else 0.0


class LexicalEmbedder:
    name = "word overlap (simple)"
    semantic = False
    threshold = 0.3   # stricter than it looks: one shared word is not enough

    def __init__(self, fallback_reason=""):
        self.fallback_reason = fallback_reason

    def embed(self, texts):
        vectors = []
        for text in texts:
            counts = {}
            for word in tokens(text):
                counts[word] = counts.get(word, 0) + 1
            vectors.append(counts)
        return vectors


class SentenceTransformerEmbedder:
    semantic = True
    threshold = 0.45   # similarity needed to say "this sentence covers that key point"

    def __init__(self, model_name):
        from sentence_transformers import SentenceTransformer  # slow import, so only when needed

        self.name = model_name
        self.model = SentenceTransformer(model_name)

    def embed(self, texts):
        return [[float(x) for x in vector] for vector in self.model.encode(list(texts), normalize_embeddings=True)]


@functools.lru_cache(maxsize=4)
def get_embedder(model_name, use_model=True):
    """The best available embedder. Never raises: falls back to word overlap."""
    if not use_model:
        return LexicalEmbedder("semantic model switched off in settings")
    try:
        return SentenceTransformerEmbedder(model_name)
    except Exception as error:  # not installed, no internet for the first download, out of memory...
        logger.warning("Semantic model %r unavailable (%s); using word overlap instead.", model_name, error)
        return LexicalEmbedder(f"{type(error).__name__}: {error}"[:200])


# ------------------------------------------------------------- coverage
def split_into_windows(text, max_windows=40):
    """Sentences, plus pairs of neighbouring sentences (a key point is sometimes spread over two)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\u061f\u06d4])\s+|\n+", text) if len(s.strip()) >= 3]
    pairs = [f"{a} {b}" for a, b in zip(sentences, sentences[1:])]
    return (sentences + pairs)[:max_windows]


@dataclass
class Coverage:
    scores: list      # best similarity (0 to 1) for each key point
    covered: list     # True when the score reaches the embedder's threshold
    method: str
    semantic: bool

    @property
    def fraction(self):
        return sum(self.covered) / len(self.covered) if self.covered else 0.0


def key_point_coverage(answer, key_points, embedder):
    n = len(key_points)
    windows = split_into_windows(answer)
    if not windows or not n:
        return Coverage([0.0] * n, [False] * n, embedder.name, embedder.semantic)
    vectors = embedder.embed(windows + list(key_points))
    window_vectors, point_vectors = vectors[: len(windows)], vectors[len(windows):]
    scores = [round(max(cosine(p, w) for w in window_vectors), 3) for p in point_vectors]
    return Coverage(scores, [s >= embedder.threshold for s in scores], embedder.name, embedder.semantic)
