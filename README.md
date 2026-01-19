# Тестовое задание AddSkill
## DEV Billing service (Django + DRF + PostgreSQL)

## Ремарки:
* В ТЗ была логическая ошибка, что при пополнении аккаунта - баланс уменьшается. В таком случае, эндпоинт "/api/transactions/account-topup/"
был бы почти полной копией эндпоинта для покупки услуги (за исключением записи transaction_type в Транзакции). Также 
не было бы возможности пополнить баланс (сделать его > 0).
* Позволил себе добавить связь Транзакций и Балансов с пользователем. Для использования добавил костыльный параметр user_id 
в тело запроса. И эндпоинт для создания пользователя по username. В дальнейшем можно добавить аутентификацию через DRF.
* Значение exchange_rate определил, как сколько единиц gross_currency_id нужно за 1 единицу currency_id. Труднее в восприятии,
но позволит безболезненно расширить список поддерживаемых валют и их конвертации друг в друга. 

## Как пользоваться API приложения: `addskill_billing` 

### Единый формат входных данных (request body)
```
{
  "sum": ...,
  "currency_id": ...,
  "gross_currency_id": ...,
  "exchange_rate": ...,
  "user_id": ...
}
```
- `sum`: строка -> Decimal, строго `> 0`
- `currency_id`: `RUB` или `USD` (case-insensitive)
- `gross_currency_id`: `RUB` или `USD` (case-insensitive), может быть `null`/отсутствовать
- `exchange_rate`: строка -> Decimal, строго `> 0`, может быть `null`/отсутствовать
- `user_id`: число, пока что передается явно (аутентификация не реализована)

### Семантика exchange_rate
`exchange_rate = сколько единиц gross_currency_id нужно за 1 единицу currency_id`

Например: 
- currency_id = "USD", gross_currency_id = "RUB", exchange_rate = 100  
  => 1 USD стоит 100 RUB (RUB per USD)
- currency_id = "RUB", gross_currency_id = "USD", exchange_rate = 0.01  
  => 1 RUB стоит 0.01 USD (USD per RUB)

### Округление
- Балансы и суммы транзакций хранятся с `decimal_places=5`.
- В сервисном слое все суммы, которые записываются в баланс/транзакцию, `quantize(...)` до `0.00001` с `ROUND_HALF_UP`.

Также в сериализаторах DRF:
- `sum` округляется до 5 знаков (ROUND_HALF_UP)
- `exchange_rate` округляется до 16 знаков (ROUND_HALF_UP)

### Ошибки
- Ошибки валидации: **HTTP 400**
- Недостаточно средств для списания: **HTTP 409** с текстом в `detail`

## API (4 POST endpoint):

### 1) POST /api/transactions/conversion/
Конвертация между балансами (RUB <-> USD).

Обязательные поля: `sum, currency_id, gross_currency_id, exchange_rate, user_id`

Семантика:
- `currency_id` = валюта, **в которую** зачисляем (target)
- `gross_currency_id` = валюта, **из которой** списываем (source)
- `sum` = сумма зачисления в target валюте

Формула списания из source:
- `gross_amount = sum * exchange_rate`

Балансовые изменения (атомарно, с select_for_update в детерминированном порядке):
- `source_balance -= gross_amount`
- `target_balance += sum`

Создаётся 1 Transaction:
- `type=conversion`
- `amount=sum` (в target валюте)
- `currency=target`
- `gross_currency=source`
- `exchange_rate=rate`

### 2) POST /api/transactions/service-spend/
Покупка услуги (уменьшает баланс). Услуги продаются в RUB.

Обязательные поля:
- всегда: `sum, currency_id, user_id`
- если оплата из USD: `gross_currency_id, exchange_rate`

Правило:
- `currency_id` ДОЛЖЕН быть `RUB`, иначе 400.

Семантика:
- `sum` = стоимость услуги в RUB.

Сценарий A (оплата из RUB):
- проверка RUB >= sum
- RUB -= sum
- Transaction: `type=service_spend, amount=sum, currency=RUB`

Сценарий B (оплата из USD, встроенная конвертация):
- требуется `gross_currency_id="USD"` и `exchange_rate>0`
- списание в USD по формуле:
  - `usd_debit = sum * exchange_rate` (exchange_rate = USD per 1 RUB)
- Transaction создается 1 шт:
  - `type=service_spend, amount=sum, currency=RUB, gross_currency=USD, exchange_rate=...`

### 3) POST /api/transactions/account-topup/
Пополнение баланса. Входящее пополнение всегда приходит в RUB (sum всегда RUB).

Обязательные поля:
- всегда: `sum, currency_id, user_id`
- если пополнение в USD: `gross_currency_id="RUB", exchange_rate`

Сценарий A: currency_id="RUB"
- RUB += sum
- Transaction: `type=account_topup, amount=sum, currency=RUB`

Сценарий B: currency_id="USD"
- требуется `gross_currency_id="RUB"` и `exchange_rate>0` (exchange_rate = RUB per 1 USD)
- формула начисления USD:
  - `usd_credit = sum / exchange_rate`

**Важное решение (зафиксировано):**
- Для `account_topup` в USD в БД Transaction.amount хранится в USD (фактически зачисленная сумма),
  а входящий `sum` в запросе остается в RUB (как в ТЗ).  
  Поэтому в ответе `transaction.amount` будет в USD, а не равен входному `sum`.

### 4) POST /api/users/
Создаёт пользователя по username. Для удобства.

Обязательные поля:
- username: строка

## Как запустить

#### 1) Подготовить окружение
```bash
pip install -r requirements.txt
```
#### 2) Создать БД PostgreSQL

#### 3) Создать .env и заполнить переменные окружения

#### 4) Накатить миграции
```bash
python manage.py migrate
```
#### 5) Запустить сервер
```bash
python manage.py runserver
```

## Как прогнать тесты
```bash
pytest
```

### P.s. Можно пользоваться админкой.