"""Root URL configuration for Campus Library Desk."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("desk.urls")),
]
