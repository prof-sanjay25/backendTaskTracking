from django.urls import path
from . import views

app_name = "employee"

urlpatterns = [
    # =========================
    # Reports - Progressive Upload System
    # =========================
    # ✅ Init report (must come before reports/<int:report_id>/)
    path("reports/init/", views.init_report, name="init_report"),
    
    # ✅ Progressive file upload
    path("reports/upload-file/", views.upload_report_file, name="upload_report_file"),
    
    # ✅ Delete uploaded file - FIXED PATH ORDER
    path(
        "reports/delete-file/<int:report_id>/<str:field_label>/",
        views.delete_report_file,
        name="delete_report_file",
    ),
    
    # ✅ Submit/finalize report
    path("reports/submit/", views.submit_report, name="submit_report"),
    
    # ✅ View reports (must come after specific paths)
    path("reports/", views.my_reports, name="my_reports"),
    path("reports/<int:report_id>/", views.view_my_report, name="view_my_report"),
    
    # =========================
    # Tasks
    # =========================
    path("tasks/", views.get_my_tasks, name="get_my_tasks"),
    path("tasks/verify-geofence/", views.verify_geofence, name="verify_geofence"),
    
    # =========================
    # Profile
    # =========================
    path("profile/", views.get_profile, name="get_profile"),
    path("profile/update/", views.update_profile, name="update_profile"),
    path("profile/change-password/", views.change_password, name="change_password"),
    
    # =========================
    # Dashboard
    # =========================
    path("dashboard/", views.dashboard_stats, name="dashboard_stats"),
]