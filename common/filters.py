# common/filters.py
from datetime import datetime
from django.db.models import Q
from superadmin.models import SiteData

def parse_task_filters(request):
    raw = {
        "from_date": request.GET.get("from_date"),
        "to_date": request.GET.get("to_date"),
        "circle": (request.GET.get("circle") or "").strip(),
        "cluster": (request.GET.get("cluster") or "").strip(),
        "site": (request.GET.get("site") or "").strip(),
        "task_type": request.GET.get("task_type"),
        "global_id": (request.GET.get("global_id") or "").strip(),
    }

    dj = {}

    # Date range
    if raw["from_date"] and raw["to_date"]:
        try:
            f = datetime.strptime(raw["from_date"], "%Y-%m-%d").date()
            t = datetime.strptime(raw["to_date"], "%Y-%m-%d").date()
            dj["planned_date__range"] = (f, t)
        except ValueError:
            pass

    # Circle
    if raw["circle"]:
        site_names = SiteData.objects.filter(circle__iexact=raw["circle"]).values_list("site_name", flat=True)
        dj["circle_q"] = Q(site__circle__iexact=raw["circle"]) | Q(site_name__in=site_names)

    # Cluster
    if raw["cluster"]:
        dj["cluster_q"] = Q(cluster__name__icontains=raw["cluster"]) | Q(site__cluster_name__icontains=raw["cluster"])

    # Site
    if raw["site"]:
        dj["site_q"] = Q(site__site_name__icontains=raw["site"]) | Q(site_name__icontains=raw["site"])

    # Task Type
    if raw["task_type"]:
        dj["task_type_q"] = Q(type__name__iexact=raw["task_type"])

    # Global ID
    if raw["global_id"]:
        dj["global_id_q"] = Q(global_id__iexact=raw["global_id"])

    return raw, dj


def apply_task_filters(qs, dj_filters):
    if "planned_date__range" in dj_filters:
        qs = qs.filter(planned_date__range=dj_filters["planned_date__range"])
    if "circle_q" in dj_filters:
        qs = qs.filter(dj_filters["circle_q"])
    if "cluster_q" in dj_filters:
        qs = qs.filter(dj_filters["cluster_q"])
    if "site_q" in dj_filters:
        qs = qs.filter(dj_filters["site_q"])
    if "task_type_q" in dj_filters:
        qs = qs.filter(dj_filters["task_type_q"])
    if "global_id_q" in dj_filters:
        qs = qs.filter(dj_filters["global_id_q"])
    return qs
