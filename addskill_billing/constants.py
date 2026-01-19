from decimal import Decimal

CURRENCY_RUB = "RUB"
CURRENCY_USD = "USD"

SUPPORTED_CURRENCY_CODES = (CURRENCY_RUB, CURRENCY_USD)

# 5 знаков после запятой для денег (балансы/транзакции)
AMOUNT_QUANT = Decimal("0.00001")

# 16 знаков после запятой для exchange_rate (как в модели)
RATE_QUANT = Decimal("0.0000000000000001")
