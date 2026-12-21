import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateStorage(FileSystemStorage):
    """
    Keeps CV files in `private_media/`, a folder that is NOT served as a website address.
    The only way to read a CV is through our own views, which check who is asking.
    """

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Private files have no public address. Use the download view.")


def get_private_storage():
    return PrivateStorage()
