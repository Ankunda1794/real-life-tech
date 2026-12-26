from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from cloudinary_storage.storage import MediaCloudinaryStorage


class ContactMessage(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.subject[:30]}"


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('it_specialist', 'IT Specialist'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='it_specialist')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    is_active = models.BooleanField(default=True)
    registered_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f"{self.user.email} — {self.get_role_display()} ({self.status})"

    def approve(self):
        self.status = 'approved'
        self.approved_at = timezone.now()
        self.save()

    def reject(self):
        self.status = 'rejected'
        self.save()


class Services(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    icon = models.CharField(
        max_length=50,
        default='bi-code-square',
        help_text='Bootstrap Icons class, e.g. bi-code-square, bi-phone, bi-cloud',
    )
    image = models.ImageField(
        upload_to='services/',
        blank=True,
        null=True,
        storage=MediaCloudinaryStorage(),
    )
    order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = 'Service'
        verbose_name_plural = 'Services'

    def __str__(self):
        return self.title


class Project(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    website_url = models.URLField(blank=True, null=True)
    order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = 'Project'
        verbose_name_plural = 'Projects'

    def __str__(self):
        return self.title


class Client(models.Model):
    name = models.CharField(max_length=200)
    logo = models.ImageField(
        upload_to='clients/',
        blank=True,
        null=True,
        storage=MediaCloudinaryStorage(),
    )
    website_url = models.URLField(blank=True, null=True)
    order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = 'Client'
        verbose_name_plural = 'Clients'

    def __str__(self):
        return self.name


class Internship(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    full_name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    institution = models.CharField(max_length=200, blank=True)
    field_of_study = models.CharField(max_length=200, blank=True)
    start_date = models.DateField(blank=True, null=True)
    duration = models.CharField(max_length=100, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    viewed = models.BooleanField(default=False)
    approved_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Internship Application'
        verbose_name_plural = 'Internship Applications'

    def __str__(self):
        return f"{self.full_name} — {self.email}"


# ============================================================
# NEW — Team member for the About page
# ============================================================
class TeamMember(models.Model):
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=120, help_text='e.g. CEO, Lead Developer, UX Designer')
    bio = models.TextField(blank=True, help_text='Short paragraph shown on the card')
    photo = models.ImageField(
        upload_to='team/',
        blank=True,
        null=True,
        storage=MediaCloudinaryStorage(),
    )
    email = models.EmailField(blank=True)
    linkedin = models.URLField(blank=True, help_text='Full LinkedIn profile URL')
    twitter = models.URLField(blank=True, help_text='Full X/Twitter profile URL')
    instagram = models.URLField(blank=True, help_text='Full Instagram profile URL')
    order = models.IntegerField(default=0, help_text='Lower numbers appear first')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = 'Team Member'
        verbose_name_plural = 'Team Members'

    def __str__(self):
        return f"{self.name} — {self.role}"