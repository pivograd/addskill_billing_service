from django.db import IntegrityError
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from .exceptions import InsufficientFundsError
from .serializers import (
    AccountTopupRequestSerializer,
    ConversionRequestSerializer,
    ServiceSpendRequestSerializer,
    TransactionSerializer, UserCreateSerializer,
)
from .services import (
    account_topup_rub,
    convert_currency,
    get_user_balances_dict,
    service_spend_rub, create_user,
)
from .constants import CURRENCY_USD

class UserCreateAPIView(GenericAPIView):
    serializer_class = UserCreateSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]

        try:
            user = create_user(username=username)
        except IntegrityError:
            return Response(
                {"username": ["username already exists"]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"id": user.id, "username": user.username},
            status=status.HTTP_201_CREATED,
        )

class ConversionTransactionAPIView(GenericAPIView):
    serializer_class = ConversionRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        target_amount = serializer.validated_data["sum"]
        target_code = serializer.validated_data["currency_id"]
        source_code = serializer.validated_data["gross_currency_id"]
        rate = serializer.validated_data["exchange_rate"]

        try:
            txn, _balances = convert_currency(
                user=user,
                target_code=target_code,
                source_code=source_code,
                target_amount=target_amount,
                rate=rate,
            )
        except InsufficientFundsError as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)

        return Response(
            {
                "transaction": TransactionSerializer(txn).data,
                "balances": get_user_balances_dict(user),
            },
            status=status.HTTP_201_CREATED,
        )


class ServiceSpendTransactionAPIView(GenericAPIView):
    serializer_class = ServiceSpendRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        rub_amount = serializer.validated_data["sum"]
        gross_currency = serializer.validated_data.get("gross_currency_id")
        rate = serializer.validated_data.get("exchange_rate")

        pay_from_usd = gross_currency == CURRENCY_USD

        try:
            txn = service_spend_rub(
                user=user,
                rub_amount=rub_amount,
                pay_from_usd=pay_from_usd,
                rate=rate,
            )
        except InsufficientFundsError as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)

        return Response(
            {
                "transaction": TransactionSerializer(txn).data,
                "balances": get_user_balances_dict(user),
            },
            status=status.HTTP_201_CREATED,
        )


class AccountTopupTransactionAPIView(GenericAPIView):
    serializer_class = AccountTopupRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        rub_amount = serializer.validated_data["sum"]
        currency_id = serializer.validated_data["currency_id"]
        gross_currency = serializer.validated_data.get("gross_currency_id")
        rate = serializer.validated_data.get("exchange_rate")

        if currency_id == "RUB":
            txn = account_topup_rub(user=user, rub_amount=rub_amount)
        else:
            txn = account_topup_rub(
                user=user,
                rub_amount=rub_amount,
                gross_currency=gross_currency,
                rate=rate,
            )

        return Response(
            {
                "transaction": TransactionSerializer(txn).data,
                "balances": get_user_balances_dict(user),
            },
            status=status.HTTP_201_CREATED,
        )
