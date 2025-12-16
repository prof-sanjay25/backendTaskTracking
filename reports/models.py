from django.db import models
from django.conf import settings
from django.utils import timezone
from django.db.models.signals import post_delete
from django.dispatch import receiver
import os

# Import User and Task models using get_user_model for flexibility (recommended in Django)
from django.contrib.auth import get_user_model
User = get_user_model()

# If Task model is in another app (like admin_panel), import accordingly:
from admin_panel.models import Task

class Report(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('wait_for_review', 'Wait for Review'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='reports'
    )
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='submitted_reports'
    )
    data = models.JSONField(default=dict)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='wait_for_review'
    )
    rejection_reason = models.TextField(blank=True, null=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    approved_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Report #{self.id} for Task {self.task.task_id}"


    class Meta:
        ordering = ["-submitted_at"]
        indexes = [
            models.Index(fields=["submitted_by", "status", "task"], name="report_perf_idx"),
            models.Index(fields=["status"], name="report_status_idx"),
            models.Index(fields=["submitted_at"], name="report_submitted_idx"),
        ]


class ReportFileUpload(models.Model):
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name='files'
    )
    field_label = models.CharField(max_length=255, blank=True, null=True)
    file = models.FileField(upload_to='report_uploads/')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='uploaded_report_files',
        null=True,
        blank=True
    )

    def __str__(self):
        return f"File {self.file.name} for Report #{self.report.id}"





@receiver(post_delete, sender=ReportFileUpload)
def delete_report_file_from_storage(sender, instance, **kwargs):
    """
    Automatically delete file from storage when ReportFileUpload is deleted.
    Prevents orphaned uploads in filesystem.
    """
    if instance.file and os.path.isfile(instance.file.path):
        try:
            os.remove(instance.file.path)
        except Exception as e:
            logger.warning(f"⚠️ Failed to delete orphaned file {instance.file.path}: {str(e)}")

@receiver(post_delete, sender=Report)
def delete_files_when_report_deleted(sender, instance, **kwargs):
    """
    Automatically cleanup all uploaded files when report is deleted.
    """
    for f in instance.files.all():
        try:
            if f.file and os.path.isfile(f.file.path):
                os.remove(f.file.path)
        except Exception as e:
            logger.warning(f"⚠️ Could not remove file for deleted report: {str(e)}")

