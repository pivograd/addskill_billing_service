from decimal import Decimal

from django.contrib.auth.models import User
from django.db import models

from .constants import CURRENCY_RUB, CURRENCY_USD, SUPPORTED_CURRENCY_CODES


class Currency(models.Model):
    class Code(models.TextChoices):
        RUB = CURRENCY_RUB, CURRENCY_RUB
        USD = CURRENCY_USD, CURRENCY_USD

    code = models.CharField(
        max_length=3,
        primary_key=True,
        choices=Code,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(code__in=list(SUPPORTED_CURRENCY_CODES)),
                name="addskill_billing_currency_supported_codes",
            )
        ]

    def __str__(self) -> str:
        return self.code


class Balance(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="balances",
    )
    currency = models.ForeignKey(
        Currency,
        on_delete=models.PROTECT,
        related_name="balances",
    )
    amount = models.DecimalField(
        max_digits=20,
        decimal_places=5,
        default=Decimal("0"),
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "currency"],
                name="uniq_user_currency_balance",
            )
        ]

    def __str__(self) -> str:
        return f"Balance(user_id={self.user.id}, currency={self.currency.id}, amount={self.amount})"


class Transaction(models.Model):
    class Type(models.TextChoices):
        CONVERSION = "conversion", "conversion"
        SERVICE_SPEND = "service_spend", "service_spend"
        ACCOUNT_TOPUP = "account_topup", "account_topup"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=Type,
    )
    amount = models.DecimalField(
        max_digits=20,
        decimal_places=5,
    )
    currency = models.ForeignKey(
        Currency,
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    gross_currency = models.ForeignKey(
        Currency,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="gross_transactions",
    )
    exchange_rate = models.DecimalField(
        max_digits=35,
        decimal_places=16,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return (
            f"Transaction(id={self.pk}, type={self.transaction_type}, amount={self.amount} {self.currency.id}, "
            f"gross={self.gross_currency.id}, rate={self.exchange_rate})"
        )
