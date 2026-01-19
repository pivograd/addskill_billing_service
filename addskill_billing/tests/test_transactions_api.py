from decimal import Decimal

import pytest

from addskill_billing.models import Balance
from addskill_billing.services import ensure_user_balances

pytestmark = pytest.mark.django_db


def set_balance(user, code: str, amount: str) -> None:
    ensure_user_balances(user)
    Balance.objects.filter(user=user, currency__code=code).update(amount=Decimal(amount))


def test_conversion_rub_to_usd_success(api_client, user):
    set_balance(user, "RUB", "1000.00000")
    set_balance(user, "USD", "0.00000")

    payload = {
        "sum": "10",
        "currency_id": "USD",
        "gross_currency_id": "RUB",
        "exchange_rate": "85",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/conversion/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "conversion"
    assert data["transaction"]["amount"] == "10.00000"
    assert data["transaction"]["currency"] == "USD"
    assert data["transaction"]["gross_currency"] == "RUB"
    assert data["transaction"]["exchange_rate"] == "85.0000000000000000"

    assert data["balances"]["RUB"] == "150.00000"
    assert data["balances"]["USD"] == "10.00000"


def test_conversion_usd_to_rub_success(api_client, user):
    set_balance(user, "RUB", "0.00000")
    set_balance(user, "USD", "2.00000")

    payload = {
        "sum": "100",
        "currency_id": "RUB",
        "gross_currency_id": "USD",
        "exchange_rate": "0.01",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/conversion/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "conversion"
    assert data["transaction"]["amount"] == "100.00000"
    assert data["transaction"]["currency"] == "RUB"
    assert data["transaction"]["gross_currency"] == "USD"
    assert data["transaction"]["exchange_rate"] == "0.0100000000000000"

    assert data["balances"]["RUB"] == "100.00000"
    assert data["balances"]["USD"] == "1.00000"


def test_conversion_insufficient_funds(api_client, user):
    set_balance(user, "RUB", "100.00000")
    set_balance(user, "USD", "0.00000")

    payload = {
        "sum": "2",
        "currency_id": "USD",
        "gross_currency_id": "RUB",
        "exchange_rate": "85",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/conversion/", payload, format="json")
    assert resp.status_code == 409
    data = resp.json()
    assert "Insufficient funds" in data["detail"]

    # Балансы не должны измениться
    rub = Balance.objects.get(user=user, currency__code="RUB").amount
    usd = Balance.objects.get(user=user, currency__code="USD").amount
    assert rub == Decimal("100.00000")
    assert usd == Decimal("0.00000")


def test_service_spend_from_rub_success(api_client, user):
    set_balance(user, "RUB", "50.00000")
    set_balance(user, "USD", "0.00000")

    payload = {
        "sum": "10",
        "currency_id": "RUB",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/service-spend/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "service_spend"
    assert data["transaction"]["amount"] == "10.00000"
    assert data["transaction"]["currency"] == "RUB"
    assert data["transaction"]["gross_currency"] is None
    assert data["transaction"]["exchange_rate"] is None

    assert data["balances"]["RUB"] == "40.00000"
    assert data["balances"]["USD"] == "0.00000"


def test_service_spend_from_usd_success(api_client, user):
    set_balance(user, "RUB", "0.00000")
    set_balance(user, "USD", "2.00000")

    payload = {
        "sum": "100",
        "currency_id": "RUB",
        "gross_currency_id": "USD",
        "exchange_rate": "0.01",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/service-spend/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "service_spend"
    assert data["transaction"]["amount"] == "100.00000"
    assert data["transaction"]["currency"] == "RUB"
    assert data["transaction"]["gross_currency"] == "USD"
    assert data["transaction"]["exchange_rate"] == "0.0100000000000000"

    # RUB не меняется, USD уменьшается
    assert data["balances"]["RUB"] == "0.00000"
    assert data["balances"]["USD"] == "1.00000"


def test_service_spend_insufficient_funds_usd(api_client, user):
    set_balance(user, "RUB", "0.00000")
    set_balance(user, "USD", "0.50000")

    payload = {
        "sum": "100",
        "currency_id": "RUB",
        "gross_currency_id": "USD",
        "exchange_rate": "0.01",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/service-spend/", payload, format="json")
    assert resp.status_code == 409
    data = resp.json()
    assert "Insufficient funds" in data["detail"]

    usd = Balance.objects.get(user=user, currency__code="USD").amount
    assert usd == Decimal("0.50000")


def test_account_topup_rub_increases_rub_balance(api_client, user):
    set_balance(user, "RUB", "0.00000")
    set_balance(user, "USD", "0.00000")

    payload = {
        "sum": "100",
        "currency_id": "RUB",
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/account-topup/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "account_topup"
    assert data["transaction"]["amount"] == "100.00000"
    assert data["transaction"]["currency"] == "RUB"
    assert data["transaction"]["gross_currency"] is None
    assert data["transaction"]["exchange_rate"] is None

    assert data["balances"]["RUB"] == "100.00000"
    assert data["balances"]["USD"] == "0.00000"


def test_account_topup_usd_increases_usd_balance(api_client, user):
    set_balance(user, "RUB", "0.00000")
    set_balance(user, "USD", "0.00000")

    payload = {
        "sum": "85",  # RUB incoming
        "currency_id": "USD",
        "gross_currency_id": "RUB",
        "exchange_rate": "85",  # RUB per 1 USD
        "user_id": user.id,
    }
    resp = api_client.post("/api/transactions/account-topup/", payload, format="json")
    assert resp.status_code == 201

    data = resp.json()
    assert data["transaction"]["transaction_type"] == "account_topup"
    assert data["transaction"]["amount"] == "1.00000"
    assert data["transaction"]["currency"] == "USD"
    assert data["transaction"]["gross_currency"] == "RUB"
    assert data["transaction"]["exchange_rate"] == "85.0000000000000000"

    assert data["balances"]["RUB"] == "0.00000"
    assert data["balances"]["USD"] == "1.00000"


@pytest.mark.parametrize(
    "url,payload",
    [
        (
            "/api/transactions/conversion/",
            {
                "sum": "0",
                "currency_id": "USD",
                "gross_currency_id": "RUB",
                "exchange_rate": "85",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/conversion/",
            {
                "sum": "1",
                "currency_id": "USD",
                "gross_currency_id": "RUB",
                "exchange_rate": "0",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/conversion/",
            {
                "sum": "1",
                "currency_id": "EUR",
                "gross_currency_id": "RUB",
                "exchange_rate": "85",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/conversion/",
            {
                "sum": "1",
                "currency_id": "USD",
                "gross_currency_id": "RUB",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/service-spend/",
            {
                "sum": "1",
                "currency_id": "USD",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/service-spend/",
            {
                "sum": "1",
                "currency_id": "RUB",
                "gross_currency_id": "USD",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/account-topup/",
            {
                "sum": "1",
                "currency_id": "USD",
                "exchange_rate": "85",
                "user_id": 1,
            },
        ),
        (
            "/api/transactions/account-topup/",
            {
                "sum": "1",
                "currency_id": "USD",
                "gross_currency_id": "USD",
                "exchange_rate": "85",
                "user_id": 1,
            },
        ),
    ],
)
def test_validation_errors_return_400(api_client, user, url, payload):
    payload = dict(payload)
    payload["user_id"] = user.id

    resp = api_client.post(url, payload, format="json")
    assert resp.status_code == 400
