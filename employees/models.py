from django.db import models
from django.conf import settings
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _


class Employee(models.Model):
    class UserType(models.TextChoices):
        AREML = "AREML", _("AREML")
        SWEAR = "SWEAR", _("SWEAR")
        THIRD_PARTY = "3rd Party", _("3rd Party")
        CUSTOMER = "Customer", _("Customer")

    class UserRole(models.TextChoices):
        DG_SME = "DG SME", _("DG SME")
        AC_SME = "AC SME", _("AC SME")
        CIRCLE_HEAD = "Circle Head", _("Circle Head")
        IME_LEAD = "IME Lead", _("IME Lead")
        SURV_LEAD = "Surveillance Lead", _("Surveillance Lead")
        INFRA_LEAD = "Infra Lead", _("Infra Lead")
        ENERGY_LEAD = "Energy Lead", _("Energy Lead")
        HSSE_LEAD = "HSSE Lead", _("HSSE Lead")
        ENERGY_MIS = "Energy MIS", _("Energy MIS")
        INFRA_MIS = "Infra MIS", _("Infra MIS")
        OPS_LEAD = "Operational Lead", _("Operational Lead")
        CLUSTER_LEAD = "Cluster Lead", _("Cluster Lead")
        SUPERVISOR = "Supervisor", _("Supervisor")
        TECHNICIAN = "Technician", _("Technician")

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="employee_profile",
        null=True,
        blank=True,
    )

    company_name = models.CharField(max_length=255)

    # ✅ Auto-generated Employee ID (e.g., EMP100001)
    employee_id = models.CharField(max_length=50, unique=True, editable=False, db_index=True)

    passport_photo = models.ImageField(upload_to="employee/passports/", blank=True, null=True)
    signature_photo = models.ImageField(upload_to="employee/signatures/", blank=True, null=True)

    mobile_number = models.CharField(
        max_length=15,
        validators=[RegexValidator(r"^\+?\d{10,15}$", "Enter a valid phone number")],
        db_index=True,  # ✅ often used for search
    )

    # 🔹 Add db_index=True for faster filtering
    user_type = models.CharField(
        max_length=50,
        choices=UserType.choices,
        default=UserType.AREML,
        db_index=True,
    )
    user_role = models.CharField(
        max_length=100,
        choices=UserRole.choices,
        default=UserRole.TECHNICIAN,
        db_index=True,
    )

    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="team_members",
        blank=True,
        null=True,
        db_index=True,  # ✅ improves filtering by manager
    )

    is_active = models.BooleanField(default=True, db_index=True)  # ✅ important for active/suspended filter

    def save(self, *args, **kwargs):
        if not self.employee_id:
            last_id = Employee.objects.order_by("-id").first()
            next_number = 100001 if not last_id else (last_id.id + 100000)
            self.employee_id = f"EMP{next_number}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.first_name if self.user else 'Unknown'} ({self.employee_id})"

    class Meta:
        indexes = [
            models.Index(fields=["user_type", "user_role"]),
            models.Index(fields=["is_active", "user_type"]),
        ]
