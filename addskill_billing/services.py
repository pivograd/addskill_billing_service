from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Iterable, Tuple

from django.contrib.auth.models import User
from django.db import transaction

from .constants import (
    AMOUNT_QUANT,
    CURRENCY_RUB,
    CURRENCY_USD,
    RATE_QUANT,
    SUPPORTED_CURRENCY_CODES,
)
from .exceptions import InsufficientFundsError
from .models import Balance, Currency, Transaction


def quantize_amount(value: Decimal) -> Decimal:
    return value.quantize(AMOUNT_QUANT, rounding=ROUND_HALF_UP)


def quantize_rate(value: Decimal) -> Decimal:
    return value.quantize(RATE_QUANT, rounding=ROUND_HALF_UP)


def ensure_user_balances(user: User) -> None:
    """
    Гарантирует наличие двух балансов для пользователя: RUB и USD.
    Если чего-то нет — создаёт.
    """
    currencies = Currency.objects.in_bulk(SUPPORTED_CURRENCY_CODES)

    for code in SUPPORTED_CURRENCY_CODES:
        if code not in currencies:
            currencies[code] = Currency.objects.create(code=code)

    for code in SUPPORTED_CURRENCY_CODES:
        Balance.objects.get_or_create(user=user, currency=currencies[code])


def create_user(username: str) -> User:
    """
    Создаёт пользователя по username.
    Пароль не задаём (unusable password), т.к. без аутентификации

    Гарантируем наличие RUB/USD балансов.
    """
    username = username.strip()
    if not username:
        raise ValueError("username must not be blank")

    with transaction.atomic():
        user = User(username=username)
        user.set_unusable_password()
        user.save()

        ensure_user_balances(user)

    return user



def _lock_user_balances(user: User, currency_codes: Iterable[str]) -> Dict[str, Balance]:
    """
    Лочим select_for_update в детерминированном порядке (по currency code),
    чтобы уменьшить риск дедлоков.
    """
    codes_sorted = sorted({code.upper() for code in currency_codes})
    locked: Dict[str, Balance] = {}

    for code in codes_sorted:
        locked[code] = (
            Balance.objects.select_for_update()
            .select_related("currency")
            .get(user=user, currency__code=code)
        )

    return locked


def get_user_balances_dict(user: User) -> Dict[str, str]:
    """
    Возвращает балансы пользователя в формате {"RUB": "0.00000", "USD": "0.00000"}.
    """
    ensure_user_balances(user)
    balances = (
        Balance.objects.filter(user=user)
        .select_related("currency")
        .order_by("currency__code")
    )
    return {b.currency.code: str(quantize_amount(b.amount)) for b in balances}


def convert_currency(
    user: User,
    target_code: str,
    source_code: str,
    target_amount: Decimal,
    rate: Decimal,
) -> Tuple[Transaction, Dict[str, Balance]]:
    """
    Конвертация между балансами (RUB <-> USD).

    target_code = валюта, В КОТОРУЮ зачисляем (target)
    source_code = валюта, ИЗ КОТОРОЙ списываем (source)
    target_amount = сумма зачисления (sum) в target валюте
    rate = exchange_rate (gross per 1 target)

    Формула gross_amount: gross_amount = target_amount * rate
    """
    target_code = target_code.upper()
    source_code = source_code.upper()

    target_amount_q = quantize_amount(target_amount)
    rate_q = quantize_rate(rate)
    gross_amount_q = quantize_amount(target_amount_q * rate_q)

    ensure_user_balances(user)

    with transaction.atomic():
        balances = _lock_user_balances(user, [target_code, source_code])

        source_balance = balances[source_code]
        target_balance = balances[target_code]

        if source_balance.amount < gross_amount_q:
            raise InsufficientFundsError(
                f"Insufficient funds in {source_code} balance. "
                f"Required: {gross_amount_q}, available: {source_balance.amount}"
            )

        source_balance.amount = quantize_amount(source_balance.amount - gross_amount_q)
        target_balance.amount = quantize_amount(target_balance.amount + target_amount_q)

        source_balance.save(update_fields=["amount"])
        target_balance.save(update_fields=["amount"])

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.Type.CONVERSION,
            amount=target_amount_q,
            currency=Currency.objects.get(code=target_code),
            gross_currency=Currency.objects.get(code=source_code),
            exchange_rate=rate_q,
        )

    return txn, balances


def service_spend_rub(
    user: User,
    rub_amount: Decimal,
    pay_from_usd: bool = False,
    rate: Decimal | None = None,
) -> Transaction:
    """
    Покупка услуги (уменьшает баланс).
    Услуги продаются в RUB, поэтому transaction.currency всегда RUB, transaction.amount = rub_amount.

    Сценарий A: pay_from_usd=False => списываем из RUB напрямую.
    Сценарий B: pay_from_usd=True  => списываем из USD сумму rub_amount * rate (rate = USD per 1 RUB).
    """
    rub_amount_q = quantize_amount(rub_amount)
    ensure_user_balances(user)

    if not pay_from_usd:
        with transaction.atomic():
            balances = _lock_user_balances(user, [CURRENCY_RUB])
            rub_balance = balances[CURRENCY_RUB]

            if rub_balance.amount < rub_amount_q:
                raise InsufficientFundsError(
                    f"Insufficient funds in {CURRENCY_RUB} balance. "
                    f"Required: {rub_amount_q}, available: {rub_balance.amount}"
                )

            rub_balance.amount = quantize_amount(rub_balance.amount - rub_amount_q)
            rub_balance.save(update_fields=["amount"])

            txn = Transaction.objects.create(
                user=user,
                transaction_type=Transaction.Type.SERVICE_SPEND,
                amount=rub_amount_q,
                currency=Currency.objects.get(code=CURRENCY_RUB),
                gross_currency=None,
                exchange_rate=None,
            )
        return txn

    # pay_from_usd=True
    if rate is None:
        raise ValueError("rate is required when pay_from_usd=True")

    rate_q = quantize_rate(rate)
    usd_debit_q = quantize_amount(rub_amount_q * rate_q)

    with transaction.atomic():
        balances = _lock_user_balances(user, [CURRENCY_USD])
        usd_balance = balances[CURRENCY_USD]

        if usd_balance.amount < usd_debit_q:
            raise InsufficientFundsError(
                f"Insufficient funds in {CURRENCY_USD} balance. "
                f"Required: {usd_debit_q}, available: {usd_balance.amount}"
            )

        usd_balance.amount = quantize_amount(usd_balance.amount - usd_debit_q)
        usd_balance.save(update_fields=["amount"])

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.Type.SERVICE_SPEND,
            amount=rub_amount_q,
            currency=Currency.objects.get(code=CURRENCY_RUB),
            gross_currency=Currency.objects.get(code=CURRENCY_USD),
            exchange_rate=rate_q,
        )

    return txn


def account_topup_rub(
    user: User,
    rub_amount: Decimal,
    gross_currency: str | None = None,
    rate: Decimal | None = None,
) -> Transaction:
    """
    Пополнение баланса. sum всегда приходит в RUB.

    Сценарий A: currency_id="RUB" => RUB += rub_amount, Transaction.amount=rub_amount, Transaction.currency=RUB.

    Сценарий B: пополнение USD из входящих RUB:
      - gross_currency должен быть "RUB"
      - rate обязателен (RUB per 1 USD)
      - USD += (rub_amount / rate)
      - Transaction.amount хранится в USD (фактически зачисленная сумма), Transaction.currency=USD,
        gross_currency=RUB, exchange_rate=rate.
    """
    rub_amount_q = quantize_amount(rub_amount)
    ensure_user_balances(user)

    if gross_currency is None:
        with transaction.atomic():
            balances = _lock_user_balances(user, [CURRENCY_RUB])
            rub_balance = balances[CURRENCY_RUB]

            rub_balance.amount = quantize_amount(rub_balance.amount + rub_amount_q)
            rub_balance.save(update_fields=["amount"])

            txn = Transaction.objects.create(
                user=user,
                transaction_type=Transaction.Type.ACCOUNT_TOPUP,
                amount=rub_amount_q,
                currency=Currency.objects.get(code=CURRENCY_RUB),
                gross_currency=None,
                exchange_rate=None,
            )
        return txn

    gross_currency = gross_currency.upper()
    if gross_currency != CURRENCY_RUB:
        raise ValueError("For USD topup gross_currency must be 'RUB'")

    if rate is None:
        raise ValueError("rate is required when gross_currency is provided")

    rate_q = quantize_rate(rate)

    # exchange_rate = RUB per 1 USD => USD = RUB / rate
    usd_credit_q = quantize_amount(rub_amount_q / rate_q)

    with transaction.atomic():
        balances = _lock_user_balances(user, [CURRENCY_USD])
        usd_balance = balances[CURRENCY_USD]

        usd_balance.amount = quantize_amount(usd_balance.amount + usd_credit_q)
        usd_balance.save(update_fields=["amount"])

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.Type.ACCOUNT_TOPUP,
            amount=usd_credit_q,
            currency=Currency.objects.get(code=CURRENCY_USD),
            gross_currency=Currency.objects.get(code=CURRENCY_RUB),
            exchange_rate=rate_q,
        )

    return txn
