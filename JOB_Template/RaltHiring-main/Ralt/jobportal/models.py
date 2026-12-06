from django.db import models

# Create your models here.
from django.db import models
from django.utils import timezone


# Roles Table
class Role(models.Model):
    RoleId = models.AutoField(primary_key=True)
    RoleName = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = 'Roles'

    def __str__(self):
        return self.RoleName


# Users Table
class User(models.Model):
    UserId = models.AutoField(primary_key=True)
    Email = models.EmailField(max_length=255, unique=True)
    PasswordHash = models.CharField(max_length=255)

    RoleId = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        db_column='RoleId'
    )

    IsEmailVerified = models.BooleanField(default=False)
    IsActive = models.BooleanField(default=True)

    LastLoginAt = models.DateTimeField(null=True, blank=True)

    CreatedAt = models.DateTimeField(default=timezone.now)
    UpdatedAt = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'Users'

    def __str__(self):
        return self.Email