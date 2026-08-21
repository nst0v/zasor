from django.urls import path

from .views import PricesView, ServiceDetailView, ServiceListView

app_name = "services"

urlpatterns = [
    path("uslugi/", ServiceListView.as_view(), name="list"),
    path("ceny/", PricesView.as_view(), name="prices"),
    path("<slug:slug>/", ServiceDetailView.as_view(), name="detail"),
]
