from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from services.similarity import cosine, get_embedder

SAMPLES = [
    ("An index makes database lookups much faster.", "Indexes speed up queries.", "should be HIGH"),
    ("I tune settings on a validation set.", "Evaluate hyperparameters on held-out data.", "should be HIGH"),
    ("An index makes database lookups much faster.", "I enjoy hiking in the mountains.", "should be LOW"),
]


class Command(BaseCommand):
    help = "Loads the semantic model used for answer scoring and shows how it compares example sentences."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="fail if the semantic model cannot be used")

    def handle(self, *args, **options):
        self.stdout.write(f"Model: {settings.EMBEDDING_MODEL}. The first run downloads it (needs internet once)...")
        embedder = get_embedder(settings.EMBEDDING_MODEL, settings.EVAL_SEMANTIC_ENABLED)
        if embedder.semantic:
            self.stdout.write(self.style.SUCCESS(f"Semantic model loaded: {embedder.name}"))
        else:
            self.stdout.write(self.style.WARNING(f"Using simple word matching instead. Reason: {embedder.fallback_reason}"))
            self.stdout.write("To use the real model: pip install sentence-transformers, make sure EVAL_SEMANTIC_ENABLED=True and you are online once.")
            if options["strict"]:
                raise CommandError("The semantic model is not available.")
        self.stdout.write(f"A key point counts as covered at similarity >= {embedder.threshold}\n")
        for first, second, expectation in SAMPLES:
            a, b = embedder.embed([first, second])
            self.stdout.write(f"  {cosine(a, b):.2f}  ({expectation})  {first!r} vs {second!r}")
