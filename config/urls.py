"""Root URL configuration.

All API endpoints are versioned under /api/v1/, so a future v2 can live
alongside v1 without breaking existing clients.
"""

from django.contrib import admin
from django.urls import include, path

api_v1_patterns = [
    path("auth/", include("accounts.urls")),
    path("", include("service_requests.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1_patterns)),
]
