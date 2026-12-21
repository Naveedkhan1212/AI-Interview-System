from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import CV


@receiver(post_delete, sender=CV)
def remove_cv_file(sender, instance, **kwargs):
    """When a CV row is deleted (even through its user), delete the PDF from disk too."""
    if instance.file:
        instance.file.storage.delete(instance.file.name)
