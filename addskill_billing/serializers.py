from decimal import ROUND_HALF_UP

from django.contrib.auth.models import User
from rest_framework import serializers

from .constants import CURRENCY_RUB, CURRENCY_USD, SUPPORTED_CURRENCY_CODES
from .models import Transaction


class CurrencyCodeField(serializers.CharField):
    default_error_messages = {
        "invalid": f"currency_id/gross_currency_id must be one of {list(SUPPORTED_CURRENCY_CODES)}"
    }

    def to_internal_value(self, data):
        if data is None:
            if self.allow_null:
                return None
            self.fail("required")

        value = super().to_internal_value(data).strip()

        if value == "":
            if self.allow_null:
                return None
            self.fail("required")

        value = value.upper()
        if value not in SUPPORTED_CURRENCY_CODES:
            self.fail("invalid")

        return value


class BaseTransactionRequestSerializer(serializers.Serializer):
    user_id = serializers.PrimaryKeyRelatedField(
        source="user",
        queryset=User.objects.all(),
        write_only=True,
    )

    sum = serializers.DecimalField(
        max_digits=20,
        decimal_places=5,
        rounding=ROUND_HALF_UP,
    )

    currency_id = CurrencyCodeField()
    gross_currency_id = CurrencyCodeField(required=False, allow_null=True)

    exchange_rate = serializers.DecimalField(
        max_digits=35,
        decimal_places=16,
        rounding=ROUND_HALF_UP,
        required=False,
        allow_null=True,
    )

    @staticmethod
    def validate_sum(value):
        if value <= 0:
            raise serializers.ValidationError("sum must be > 0")
        return value

    @staticmethod
    def validate_exchange_rate(value):
        if value is None:
            return value
        if value <= 0:
            raise serializers.ValidationError("exchange_rate must be > 0")
        return value


class ConversionRequestSerializer(BaseTransactionRequestSerializer):
    gross_currency_id = CurrencyCodeField(required=True, allow_null=False)
    exchange_rate = serializers.DecimalField(
        max_digits=35,
        decimal_places=16,
        rounding=ROUND_HALF_UP,
        required=True,
        allow_null=False,
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)

        target = attrs["currency_id"]
        source = attrs["gross_currency_id"]

        if target == source:
            raise serializers.ValidationError(
                {"gross_currency_id": "gross_currency_id must be different from currency_id"}
            )

        allowed_pairs = {
            (CURRENCY_RUB, CURRENCY_USD),  # source=RUB, target=USD
            (CURRENCY_USD, CURRENCY_RUB),  # source=USD, target=RUB
        }
        if (source, target) not in allowed_pairs:
            raise serializers.ValidationError("Unsupported conversion pair")

        return attrs


class ServiceSpendRequestSerializer(BaseTransactionRequestSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)

        if attrs["currency_id"] != CURRENCY_RUB:
            raise serializers.ValidationError(
                {"currency_id": "service_spend is always in RUB (currency_id must be RUB)"}
            )

        gross = attrs.get("gross_currency_id")
        rate = attrs.get("exchange_rate")

        if gross is None:
            return attrs

        if gross != CURRENCY_USD:
            raise serializers.ValidationError(
                {"gross_currency_id": "Allowed only gross_currency_id='USD' or null/absent"}
            )

        if rate is None:
            raise serializers.ValidationError(
                {"exchange_rate": "exchange_rate is required when gross_currency_id='USD'"}
            )

        return attrs


class AccountTopupRequestSerializer(BaseTransactionRequestSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)

        currency_id = attrs["currency_id"]
        gross = attrs.get("gross_currency_id")
        rate = attrs.get("exchange_rate")

        if currency_id == CURRENCY_RUB:
            # для RUB-пополнения conversion-поля запрещены.
            if gross is not None or rate is not None:
                raise serializers.ValidationError(
                    "For RUB topup gross_currency_id/exchange_rate must be omitted or null."
                )
            return attrs

        # currency_id == USD
        if gross is None:
            raise serializers.ValidationError(
                {"gross_currency_id": "gross_currency_id is required when topping up USD"}
            )
        if gross != CURRENCY_RUB:
            raise serializers.ValidationError(
                {"gross_currency_id": "For USD topup gross_currency_id must be 'RUB'"}
            )
        if rate is None:
            raise serializers.ValidationError(
                {"exchange_rate": "exchange_rate is required when topping up USD"}
            )

        return attrs


class TransactionSerializer(serializers.ModelSerializer):
    currency = serializers.SlugRelatedField(slug_field="code", read_only=True)
    gross_currency = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Transaction
        fields = (
            "id",
            "transaction_type",
            "amount",
            "currency",
            "gross_currency",
            "exchange_rate",
            "created_at",
        )

class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)

    @staticmethod
    def validate_username(value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("username must not be blank")

        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("username already exists")

        return value
