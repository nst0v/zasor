from django.urls import path

from .views import AboutView, ConsentView, ContactsView, PrivacyView

app_name = "pages"

urlpatterns = [
    path("o-kompanii/", AboutView.as_view(), name="about"),
    path("kontakty/", ContactsView.as_view(), name="contacts"),
    path("politika-konfidencialnosti/", PrivacyView.as_view(), name="privacy"),
    path("soglasie-na-obrabotku-personalnyh-dannyh/", ConsentView.as_view(), name="consent"),
]
