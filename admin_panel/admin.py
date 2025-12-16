from django.contrib import admin
from .models import  Task, TaskType, Cluster  # add other models as needed
from superadmin.models import SiteData
from django.contrib import admin
from .models import Task

admin.site.register(Task)

admin.site.register(SiteData)


