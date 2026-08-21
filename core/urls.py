from django.urls import path

from leads.views import LeadCreateView
from .views import HomeView

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("zayavka/", LeadCreateView.as_view(), name="lead_create"),
]
