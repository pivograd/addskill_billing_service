from django.urls import path

from .views import (
    AccountTopupTransactionAPIView,
    ConversionTransactionAPIView,
    ServiceSpendTransactionAPIView,
    UserCreateAPIView,
)

urlpatterns = [
    path("users/", UserCreateAPIView.as_view()),
    path("transactions/conversion/", ConversionTransactionAPIView.as_view()),
    path("transactions/service-spend/", ServiceSpendTransactionAPIView.as_view()),
    path("transactions/account-topup/", AccountTopupTransactionAPIView.as_view()),
]
