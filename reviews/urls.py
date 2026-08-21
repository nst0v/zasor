from django.urls import path

from .views import ReviewListView

app_name = "reviews"

urlpatterns = [path("otzyvy/", ReviewListView.as_view(), name="list")]
