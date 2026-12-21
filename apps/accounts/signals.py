from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CandidateProfile, User


@receiver(post_save, sender=User)
def create_candidate_profile(sender, instance, created, **kwargs):
    """Every new candidate automatically gets an empty profile."""
    if created and instance.role == User.Role.CANDIDATE:
        CandidateProfile.objects.get_or_create(user=instance)
