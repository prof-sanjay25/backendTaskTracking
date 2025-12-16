from datetime import datetime
import math
import json
import logging
from django.db.models import Q, Count, Value, Case, When, CharField
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from rest_framework import status
from django.db import connection
from admin_panel.models import Task, Cluster
from reports.models import Report, ReportFileUpload
from superadmin.models import SiteData
from authentication.models import User
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q, Max, Case, When, Value, IntegerField
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination




logger = logging.getLogger(__name__)


# =========================
# Helpers
# =========================

def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance in meters between two GPS points (Haversine formula)."""
    R = 6371000  # Earth radius in meters
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))


CATEGORY_KEYS = {
    "DG PM": ["full services", "top-up"],
    "DG CM": ["toh", "moh", "cm"],
    "AC PM": ["ac pm"],
    "AC CM": ["ac cm"],
    "Site Visit": ["site visit"],
}


def annotate_task_category(qs):
    """Annotate queryset with task_category using TaskType.name and title matching."""
    whens = []
    for cat, needles in CATEGORY_KEYS.items():
        q = Q()
        for n in needles:
            q |= Q(type__name__icontains=n) | Q(title__icontains=n)
        whens.append(When(q, then=Value(cat)))

    return qs.annotate(
        task_category=Case(
            *whens,
            default=Coalesce("type__name", Value("Other")),
            output_field=CharField(),
        )
    )


def safe_float(val):
    """Safely convert to float or None."""
    if val in [None, "", "null", "None"]:
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return None





class CustomPageNumberPagination(PageNumberPagination):
    """DRF pagination compatible with Flutter's infinite scroll"""
    page_size = 20
    page_size_query_param = "limit"
    max_page_size = 100



from math import radians, sin, cos, atan2, sqrt
from superadmin.models import SiteData

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def verify_geofence(request):
    """
    POST /employee/tasks/verify-geofence/
    Validate if the user's current coordinates are within the configured site geofence.
    """
    user = request.user
    logger.info(f"📍 verify_geofence called by {user.email} — body: {request.data}")

    task_id = request.data.get("task_id")
    lat = request.data.get("latitude")
    lon = request.data.get("longitude")

    # --- Basic validation ---
    if not task_id:
        return Response({"status": "error", "message": "Missing task_id."}, status=400)
    if not lat or not lon:
        return Response({"status": "error", "message": "Missing coordinates."}, status=400)

    try:
        user_lat = float(lat)
        user_lon = float(lon)
    except (TypeError, ValueError):
        return Response({"status": "error", "message": "Invalid latitude/longitude."}, status=400)

    # --- Fetch assigned task ---
    try:
        task = Task.objects.select_related("site").get(task_id=task_id, assigned_to=user)
    except Task.DoesNotExist:
        return Response(
            {"status": "error", "message": "Task not found or not assigned to user."},
            status=404,
        )

    # --- Resolve site coordinates (with fallback) ---
    site_lat = None
    site_lon = None

    if task.site and task.site.latitude and task.site.longitude:
        site_lat = float(task.site.latitude)
        site_lon = float(task.site.longitude)
    elif task.global_id:
        site_obj = SiteData.objects.filter(global_id=task.global_id).first()
        if site_obj and site_obj.latitude and site_obj.longitude:
            site_lat = float(site_obj.latitude)
            site_lon = float(site_obj.longitude)
            logger.info(f"🌍 Fallback site found for task {task_id}: {site_obj.site_name}")

    if site_lat is None or site_lon is None:
        return Response(
            {"status": "error", "message": "Site coordinates not configured."},
            status=400,
        )

    # --- Calculate distance (Haversine) ---
    R = 6371000  # meters
    d_lat = radians(site_lat - user_lat)
    d_lon = radians(site_lon - user_lon)
    a = sin(d_lat / 2) ** 2 + cos(radians(user_lat)) * cos(radians(site_lat)) * sin(d_lon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    distance = R * c

    # --- Allowed radius ---
    allowed_radius = float(getattr(settings, "GEOFENCE_LIMIT_M", 300))
    inside = distance <= allowed_radius

    logger.info(
        f"[GeoVerify] user={user.email} task={task_id} dist={distance:.2f}m "
        f"allowed={allowed_radius}m inside={inside}"
    )

    # --- Build response ---
    if inside:
        return Response({
            "status": "ok",
            "message": f"Within {allowed_radius} m limit ({distance:.1f} m away)",
            "distance": round(distance, 2),
            "allowed_radius": allowed_radius,
        })
    else:
        return Response({
            "status": "outside",
            "message": f"Outside geofence: {distance:.1f} m away (limit {allowed_radius} m)",
            "distance": round(distance, 2),
            "allowed_radius": allowed_radius,
        })







import json
import logging
from django.db import transaction
from django.utils import timezone
from django.conf import settings
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.response import Response
from rest_framework import status

from reports.models import Report, ReportFileUpload
from admin_panel.models import Task


logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def init_report(request):
    """
    Initializes an empty draft report for a task.
    Called when user opens a report form for a task.
    """
    user = request.user
    task_id = request.data.get("task_id")

    if not task_id:
        return Response(
            {"error": "Missing task_id"},
            status=status.HTTP_400_BAD_REQUEST
        )

    task = Task.objects.filter(task_id=task_id, assigned_to=user).first()
    if not task:
        return Response(
            {"error": "Task not found or not assigned"},
            status=status.HTTP_404_NOT_FOUND
        )

    # ✅ Get or create draft report
    report, created = Report.objects.get_or_create(
        task=task,
        submitted_by=user,
        defaults={'status': 'pending'}
    )

    # ✅ If report already exists but was submitted, create a new draft
    if not created and report.status != 'pending':
        report = Report.objects.create(
            task=task,
            submitted_by=user,
            status='pending'
        )
        created = True

    return Response({
        "report_id": report.id,
        "message": "Draft report ready" if created else "Draft resumed"
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser])
def upload_report_file(request):
    """
    Upload or replace a file for a specific report field.
    - If the same field_label already exists → overwrite old file.
    - If new → create a new file record.
    """
    user = request.user
    report_id = request.data.get("report_id")
    field_label = request.data.get("field_label")
    file = request.FILES.get("file")

    # --- Validation ---
    if not all([report_id, field_label, file]):
        return Response(
            {"error": "Missing report_id, field_label, or file"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # ✅ Verify report ownership and status
    try:
        report = Report.objects.select_related('task', 'submitted_by').get(
            id=report_id,
            submitted_by=user,
            status='pending'  # ✅ Only allow uploads to pending reports
        )
    except Report.DoesNotExist:
        return Response(
            {"error": "Report not found, not yours, or already submitted"},
            status=status.HTTP_404_NOT_FOUND
        )

    # ✅ Use transaction for atomic operations
    try:
        with transaction.atomic():
            # ✅ Lock the row for update to prevent race conditions
            existing = ReportFileUpload.objects.select_for_update().filter(
                report=report,
                field_label=field_label
            ).first()

            if existing:
                # Replace existing file
                try:
                    if existing.file:
                        existing.file.delete(save=False)
                except Exception as e:
                    logger.warning(f"Failed to delete old file: {e}")

                existing.file = file
                existing.uploaded_by = user
                existing.save(update_fields=["file", "uploaded_by", "uploaded_at"])

                logger.info(f"✅ File replaced for report {report.id}, field '{field_label}'")

                return Response({
                    "message": "File replaced successfully",
                    "file_id": existing.id,
                    "status": "replaced",
                    "file_url": existing.file.url if existing.file else None
                }, status=status.HTTP_200_OK)
            else:
                # Create new file entry
                upload = ReportFileUpload.objects.create(
                    report=report,
                    field_label=field_label,
                    file=file,
                    uploaded_by=user
                )

                logger.info(f"✅ New file uploaded for report {report.id}, field '{field_label}'")

                return Response({
                    "message": "File uploaded successfully",
                    "file_id": upload.id,
                    "status": "created",
                    "file_url": upload.file.url if upload.file else None
                }, status=status.HTTP_201_CREATED)

    except Exception as e:
        logger.exception(f"File upload failed for report {report_id}")
        return Response(
            {"error": "Failed to upload file"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_report_file(request, report_id, field_label):
    """
    Deletes a file uploaded for a specific report field_label.
    """
    user = request.user

    try:
        with transaction.atomic():
            upload = ReportFileUpload.objects.select_for_update().filter(
                report__id=report_id,
                report__submitted_by=user,
                report__status='pending',  # ✅ Only allow deletes from pending reports
                field_label=field_label
            ).first()

            if not upload:
                return Response(
                    {"error": "File not found or already submitted"},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Delete physical file and record
            try:
                if upload.file:
                    upload.file.delete(save=False)
            except Exception as e:
                logger.warning(f"Failed to delete physical file: {e}")

            upload.delete()

            logger.info(f"🗑️ File deleted for report {report_id}, field '{field_label}'")

    except Exception as e:
        logger.exception(f"File deletion failed for report {report_id}")
        return Response(
            {"error": "Failed to delete file"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response(
        {"message": f"File '{field_label}' deleted successfully"},
        status=status.HTTP_200_OK
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_report(request):
    """
    Finalizes a report submission after all files are uploaded (Progressive Upload System).
    """
    user = request.user
    report_id = request.data.get("report_id")
    task_id = request.data.get("task_id")  # ✅ Accept as fallback/reference
    form_data_raw = request.data.get("form_data")

    # ✅ Parse form data
    try:
        form_data = json.loads(form_data_raw) if isinstance(form_data_raw, str) else form_data_raw
    except Exception:
        return Response(
            {"error": "Invalid form_data JSON"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # ✅ Find report by report_id (primary) or task_id (fallback)
    report = None
    if report_id:
        report = Report.objects.select_related('task', 'task__site').filter(
            id=report_id,
            submitted_by=user,
            status='pending'
        ).first()
    elif task_id:
        # Fallback: find pending report by task
        report = Report.objects.select_related('task', 'task__site').filter(
            task__task_id=task_id,
            submitted_by=user,
            status='pending'
        ).first()

    if not report:
        return Response(
            {"error": "Report not found, already submitted, or not yours"},
            status=status.HTTP_404_NOT_FOUND
        )

    # ✅ Geofencing validation
    user_lat = request.data.get("latitude")
    user_lon = request.data.get("longitude")

    GEOFENCE_LIMIT_M = getattr(settings, "GEOFENCE_LIMIT_M", 1000)

    if user_lat and user_lon:
        try:
            user_lat = float(user_lat)
            user_lon = float(user_lon)

            if report.task and hasattr(report.task, 'site') and report.task.site:
                site = report.task.site
                if site.latitude and site.longitude:
                    distance = haversine(
                        user_lat, user_lon,
                        float(site.latitude), float(site.longitude)
                    )

                    if distance > GEOFENCE_LIMIT_M:
                        logger.warning(
                            f"⚠️ Geofence violation: User {user.email} is {distance:.2f}m "
                            f"from site (limit: {GEOFENCE_LIMIT_M}m)"
                        )
                        return Response(
                            {
                                "error": f"You are outside the allowed {GEOFENCE_LIMIT_M}m geofence",
                                "distance_m": round(distance, 2)
                            },
                            status=status.HTTP_403_FORBIDDEN
                        )
        except (ValueError, TypeError) as e:
            logger.error(f"Invalid coordinates: {e}")
            return Response(
                {"error": "Invalid latitude/longitude format"},
                status=status.HTTP_400_BAD_REQUEST
            )

    # ✅ Transaction ensures atomic update
    try:
        with transaction.atomic():
            report.data = form_data
            report.status = "wait_for_review"
            report.submitted_at = timezone.now()
            report.save(update_fields=["data", "status", "submitted_at"])

            # ✅ Update task status
            if report.task.status != "wait_for_review":
                report.task.status = "wait_for_review"
                report.task.save(update_fields=["status"])

        logger.info(f"✅ Report {report.id} finalized by {user.email}")

        return Response({
            "message": "Report submitted successfully",
            "report_id": report.id
        }, status=status.HTTP_200_OK)

    except Exception as e:
        logger.exception(f"Report submission failed for report {report_id}")
        return Response(
            {"error": "Failed to submit report"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_reports(request):
    user = request.user
    logger.info(f"🔍 my_reports called by user: {user.email}")
    filters = Q(submitted_by=user)

    # -----------------------
    # Filters
    # -----------------------
    from_date, to_date = request.GET.get("from_date"), request.GET.get("to_date")
    if from_date:
        try:
            filters &= Q(submitted_at__date__gte=datetime.strptime(from_date, "%Y-%m-%d").date())
        except ValueError:
            pass
    if to_date:
        try:
            filters &= Q(submitted_at__date__lte=datetime.strptime(to_date, "%Y-%m-%d").date())
        except ValueError:
            pass

    if task_type := request.GET.get("task_type"):
        filters &= Q(task__type__name__icontains=task_type)
    if cluster := request.GET.get("cluster"):
        filters &= Q(task__cluster__name__icontains=cluster) | Q(task__site__cluster_name__icontains=cluster)
    if site := request.GET.get("site"):
        filters &= Q(task__site__site_name__icontains=site) | Q(task__site_name__icontains=site)
    if global_id := request.GET.get("global_id"):
        filters &= Q(task__global_id__iexact=global_id)
    if status_filter := request.GET.get("status"):
        filters &= Q(status__icontains=status_filter)
    if search := request.GET.get("search"):
        s = search.strip()
        filters &= (
            Q(task__task_id__icontains=s)
            | Q(task__title__icontains=s)
            | Q(task__type__name__icontains=s)
            | Q(task__site__site_name__icontains=s)
            | Q(task__site_name__icontains=s)
            | Q(task__cluster__name__icontains=s)
            | Q(task__global_id__icontains=s)
        )

    # -----------------------
    # Optimized Query
    # -----------------------
    reports = (
        Report.objects.filter(filters)
        .select_related("task", "task__type", "task__cluster", "task__site")
        .only(
            "id",
            "status",
            "submitted_at",
            "approved_at",
            "rejection_reason",
            "task__task_id",
            "task__type__name",
            "task__global_id",
            "task__site__site_name",
            "task__cluster__name",
            "task__planned_date",
            "task__deadline",
            "task__site_name",
        )
        .defer("data")
    )

    # -----------------------
    # Smart ordering:
    #   1. Pending → oldest review first
    #   2. Wait_for_review → most recent submission first
    #   3. Completed / Approved → most recent first
    # -----------------------
    reports = reports.annotate(
        priority=Case(
            When(status__in=["pending", "rejected"], then=Value(1)),
            When(status__in=["wait_for_review"], then=Value(2)),
            When(status__in=["completed", "approved"], then=Value(3)),
            default=Value(4),
            output_field=IntegerField(),
        )
    ).order_by("priority", "-submitted_at")

    paginator = CustomPageNumberPagination()
    page = paginator.paginate_queryset(reports, request)

    data = []
    for report in page:
        task = report.task
        resolved_site_name = task.site_name or (task.site.site_name if task.site else "")
        data.append({
            "report_id": report.id,
            "task_id": task.task_id,
            "task_type": task.type.name if task.type else "",
            "global_id": task.global_id,
            "site_name": resolved_site_name,
            "cluster_name": task.cluster.name if task.cluster else "",
            "planned_date": task.planned_date,
            "deadline": task.deadline,
            "status": report.status,
            "submitted_at": report.submitted_at,
            "approved_at": report.approved_at,
            "rejection_reason": report.rejection_reason if report.status == "rejected" else None,
        })

    logger.info(f"📦 Returning {len(data)} reports for {user.email}")
    return paginator.get_paginated_response(data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def view_my_report(request, report_id):
    user = request.user
    try:
        report = Report.objects.select_related("task").prefetch_related("files").get(id=report_id, submitted_by=user)
    except Report.DoesNotExist:
        return Response({"error": "Report not found"}, status=404)

    task = report.task
    return Response({
        "report_id": report.id,
        "task_id": task.task_id,
        "task_type": task.type.name if task.type else "",
        "global_id": task.global_id,
        "site_name": task.site_name or (task.site.site_name if task.site else ""),
        "cluster_name": task.cluster.name if task.cluster else "",
        "planned_date": task.planned_date,
        "deadline": task.deadline,
        "status": report.status,
        "submitted_at": report.submitted_at,
        "approved_at": report.approved_at,
        "rejection_reason": report.rejection_reason if report.status == "rejected" else None,
        "form_data": report.data,
        "files": [{"label": f.field_label, "url": request.build_absolute_uri(f.file.url)} for f in report.files.all()],
    })




# =====================================================
# 4️⃣ Task Handling APIs
# =====================================================



@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_my_tasks(request):
    """
    GET /employee/tasks/
    Paginated, filtered task list for employees.
    Recent submissions appear first for completed / review states.
    """
    user = request.user
    logger.info(f"🔍 get_my_tasks called by user: {user.email}")
    filters = Q(assigned_to=user)

    # -----------------------
    # Filters
    # -----------------------
    from_date = request.GET.get("from_date")
    to_date = request.GET.get("to_date")
    if from_date:
        try:
            filters &= Q(planned_date__gte=datetime.strptime(from_date.strip(), "%Y-%m-%d").date())
        except ValueError:
            pass
    if to_date:
        try:
            filters &= Q(planned_date__lte=datetime.strptime(to_date.strip(), "%Y-%m-%d").date())
        except ValueError:
            pass

    task_type = request.GET.get("task_type")
    if task_type:
        filters &= Q(type__name__icontains=task_type.strip())

    cluster = request.GET.get("cluster")
    if cluster:
        c = cluster.strip()
        filters &= (
            Q(cluster__name__icontains=c) |
            Q(site__cluster_name__icontains=c)
        )

    site = request.GET.get("site")
    if site:
        s = site.strip()
        filters &= (
            Q(site__site_name__icontains=s) |
            Q(site_name__icontains=s)
        )

    global_id = request.GET.get("global_id")
    if global_id:
        filters &= Q(global_id__iexact=global_id.strip())

    search = request.GET.get("search")
    if search:
        s = search.strip()
        filters &= (
            Q(task_id__icontains=s) |
            Q(title__icontains=s) |
            Q(type__name__icontains=s) |
            Q(site__site_name__icontains=s) |
            Q(site_name__icontains=s) |
            Q(cluster__name__icontains=s) |
            Q(site__cluster_name__icontains=s) |
            Q(global_id__icontains=s)
        )

    # -----------------------
    # Annotate latest report date
    # -----------------------
    tasks = (
        Task.objects.filter(filters)
        .select_related("type", "cluster", "assigned_by", "site")
        .prefetch_related("reports")
        .annotate(latest_submitted_at=Max("reports__submitted_at"))
    )

    # -----------------------
    # Order logic:
    #   1. Tasks waiting for review or completed → latest_submitted_at DESC
    #   2. Pending / rejected → assigned_date DESC
    # -----------------------
    tasks = tasks.order_by("-latest_submitted_at", "-assigned_date")

    paginator = CustomPageNumberPagination()
    page = paginator.paginate_queryset(tasks, request)

    site_cache = {}
    task_list = []

    for task in page:
        user_reports = list(
            task.reports.filter(submitted_by=user)
            .only("id", "status", "submitted_at", "approved_at", "rejection_reason")
        )
        latest_report = user_reports[0] if user_reports else None
        task_status = latest_report.status if latest_report else "pending"

        resolved_site_name = task.site_name or (task.site.site_name if task.site else "")
        site_lat = None
        site_lon = None

        # Try linked site first
        if task.site and task.site.latitude and task.site.longitude:
            site_lat = safe_float(task.site.latitude)
            site_lon = safe_float(task.site.longitude)

        # Fallback to SiteData
        elif task.global_id:
            if task.global_id in site_cache:
                site_obj = site_cache[task.global_id]
            else:
                site_obj = SiteData.objects.filter(global_id=task.global_id).first()
                site_cache[task.global_id] = site_obj

            if site_obj and site_obj.latitude and site_obj.longitude:
                site_lat = safe_float(site_obj.latitude)
                site_lon = safe_float(site_obj.longitude)
                logger.info(f"🌍 Fallback site {task.task_id}: {site_obj.site_name} ({site_lat}, {site_lon})")

        task_list.append({
            "task_id": task.task_id,
            "task_name": task.title,
            "task_type": task.type.name if task.type else "",
            "global_id": task.global_id,
            "site_name": resolved_site_name,
            "cluster_name": task.cluster.name if task.cluster else "",
            "assigned_date": task.assigned_date,
            "planned_date": task.planned_date,
            "deadline": task.deadline,
            "status": task_status,
            "employee_name": user.first_name,
            "employee_email": user.email,
            "assigned_by": task.assigned_by.first_name if task.assigned_by else "",
            "assigned_by_email": task.assigned_by.email if task.assigned_by else "",
            "site_lat": site_lat,
            "site_lon": site_lon,
            "reports": [
                {
                    "report_id": r.id,
                    "status": r.status,
                    "submitted_at": r.submitted_at,
                    "approved_at": r.approved_at,
                    "rejection_reason": r.rejection_reason,
                }
                for r in user_reports
            ],
        })

    return paginator.get_paginated_response(task_list)






# =====================================================
# 5️⃣ Profile Management APIs
# =====================================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_profile(request):
    user = request.user
    employee = getattr(user, "employee_profile", None)
    return Response({
        "name": user.first_name,
        "email": user.email,
        "company_name": getattr(employee, "company_name", None),
        "employee_id": getattr(employee, "employee_id", None),
        "mobile_number": getattr(employee, "mobile_number", None),
        "passport_photo": request.build_absolute_uri(employee.passport_photo.url) if employee and employee.passport_photo else None,
        "signature_photo": request.build_absolute_uri(employee.signature_photo.url) if employee and employee.signature_photo else None,
    })


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_profile(request):
    user = request.user
    if not (new_name := request.data.get("name")):
        return Response({"error": "Name is required"}, status=400)
    user.first_name = new_name
    user.save(update_fields=["first_name"])
    return Response({"message": "Name updated successfully"})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password(request):
    user = request.user
    old_password, new_password = request.data.get("old_password"), request.data.get("new_password")
    if not all([old_password, new_password]):
        return Response({"error": "Old and new passwords are required"}, status=400)
    if not user.check_password(old_password):
        return Response({"error": "Old password is incorrect"}, status=403)
    user.set_password(new_password)
    user.save()
    return Response({"message": "Password changed successfully"})



# =====================================================
# 6️⃣ Dashboard Stats
# =====================================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_stats(request):
    """
    Employee dashboard stats (scoped to logged-in user).
    No filters applied — shows all tasks assigned to this employee.
    """
    user = request.user
    cache_key = f"dashboard_stats_{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        return Response(cached_data)

    tasks = Task.objects.filter(assigned_to=user)

    # Task Type Breakdown (Pie chart style)
    TASK_TITLES = ["DG PM", "DG CM", "AC PM", "AC CM", "Site Visit"]

    task_type_stats = []
    for name in TASK_TITLES:
        task_qs = tasks.filter(title=name)
        total = task_qs.count()
        completed = task_qs.filter(status="completed").count()
        pending = task_qs.filter(status="pending").count()
        review = task_qs.filter(status="wait_for_review").count()
        task_type_stats.append({
            "task_name": name,
            "total": total,
            "completed": completed,
            "pending": pending,
            "wait_for_review": review,
            "completion_rate": round((completed / total) * 100, 1) if total > 0 else 0.0,
            "color": "#1976D2"
        })

    # Trends (Graph data)
    daily_trends = list(
        tasks.annotate(day=TruncDate("created_at"))
        .values("day", "title", "status")
        .annotate(total=Count("id"))
        .order_by("day")
    )

    monthly_trends = list(
        tasks.annotate(month=TruncMonth("created_at"))
        .values("month", "title", "status")
        .annotate(total=Count("id"))
        .order_by("month")
    )

    # Cluster Stats
    cluster_stats = list(
        tasks.values("cluster__id", "cluster__name")
        .annotate(
            total=Count("id"),
            completed=Count("id", filter=Q(status="completed")),
            pending=Count("id", filter=Q(status="pending")),
            wait_for_review=Count("id", filter=Q(status="wait_for_review")),
        )
        .filter(total__gt=0)
    )

    # Recent Tasks (Optimized)
    recent_tasks_list = []
    for t in tasks.select_related("type", "site").order_by("-created_at")[:5]:
        recent_tasks_list.append({
            "task_id": t.task_id,
            "title": t.title,
            "type": t.type.name if t.type else "N/A",
            "status": t.status,
            "created_at": t.created_at,
            "global_id": t.global_id,
            "site_name": t.site.site_name if t.site else "N/A",
        })

    # Summary Stats (Single Query)
    status_counts = tasks.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(status="completed")),
        pending=Count("id", filter=Q(status="pending")),
        wait_for_review=Count("id", filter=Q(status="wait_for_review")),
    )

    # Final Response
    stats = {
        "total_tasks": status_counts["total"],
        "completed_tasks": status_counts["completed"],
        "pending_tasks": status_counts["pending"],
        "wait_for_review_tasks": status_counts["wait_for_review"],
        "task_type_stats": task_type_stats,
        "clusters": cluster_stats,
        "daily_trends": daily_trends,
        "monthly_trends": monthly_trends,
        "recent_tasks": recent_tasks_list,
    }

    cache.set(cache_key, stats, timeout=300)

    return Response(stats)