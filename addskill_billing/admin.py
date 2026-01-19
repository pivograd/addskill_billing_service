from django.contrib import admin

from .models import Balance, Currency, Transaction


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("code",)


@admin.register(Balance)
class BalanceAdmin(admin.ModelAdmin):
    list_display = ("user_id", "currency", "amount")
    list_select_related = ("user", "currency")
    search_fields = ("user__username", "user__id", "currency__code")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user_id",
        "transaction_type",
        "amount",
        "currency",
        "gross_currency",
        "exchange_rate",
        "created_at",
    )
    list_select_related = ("user", "currency", "gross_currency")
    search_fields = ("user__username", "user__id", "transaction_type")
    list_filter = ("transaction_type", "currency__code", "gross_currency__code")
