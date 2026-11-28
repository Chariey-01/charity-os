from cryptography.fernet import Fernet
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Print a new CHARITYOS_TOKEN_KEY (encrypts OAuth tokens at rest). Keep it secret."

    def handle(self, *args, **options):
        self.stdout.write(Fernet.generate_key().decode())
