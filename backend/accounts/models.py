from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "ADMIN")
        return super().create_superuser(
            username, email, password, **extra_fields
        )


class User(AbstractUser):

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        INSPECTOR = "INSPECTOR", "Inspector"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.INSPECTOR,
    )

    objects = CustomUserManager()

    def __str__(self):
        return f"{self.username} ({self.role})"