from django.core.management.base import BaseCommand, CommandError

from services.llm import get_llm
from services.ollama_client import OllamaConfigError


class Command(BaseCommand):
    help = "Checks that the local AI (Ollama) is running and the model answers. Use --quick to skip the test prompts."

    def add_arguments(self, parser):
        parser.add_argument("--quick", action="store_true", help="only check that Ollama and the model exist")

    def handle(self, *args, **options):
        try:
            llm = get_llm()
        except OllamaConfigError as error:
            raise CommandError(str(error))

        status = llm.status()
        if not status["running"]:
            raise CommandError(status["error"])
        self.stdout.write(self.style.SUCCESS(f"Ollama is running (version {status['version'] or 'unknown'}) at {llm.base_url}"))
        names = ", ".join(m["name"] for m in status["models"]) or "none"
        self.stdout.write(f"Installed models: {names}")
        if not status["model_ready"]:
            raise CommandError(f"The model '{llm.model}' is not installed. Run: ollama pull {llm.model}")
        self.stdout.write(self.style.SUCCESS(f"Model '{llm.model}' is installed."))
        if options["quick"]:
            return

        self.stdout.write("Running test prompts (the first one can take a while while the model loads)...")
        failed = False
        for name, result in llm.self_test().items():
            if result["ok"]:
                speed = f", {result['tokens_per_second']} tokens/s" if result["tokens_per_second"] else ""
                self.stdout.write(self.style.SUCCESS(f"  {name} test OK in {result['seconds']} s{speed}: {result['reply']}"))
            else:
                failed = True
                self.stdout.write(self.style.ERROR(f"  {name} test FAILED: {result['error'] or result['reply']}"))
        if failed:
            raise CommandError("The AI engine is not working correctly yet.")
        self.stdout.write(self.style.SUCCESS("The local AI engine is ready."))
