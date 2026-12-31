# Fast Food Shop (AWS serverless)

Online ordering for a fast food shop ("Crispy Corner").

CDK v2 / TypeScript infrastructure, Python 3.12 Lambda (`lambdas/fastfood.py`, UI in `lambdas/shop.html`).

Browser -> Lambda Function URL -> Lambda -> DynamoDB (2 tables)

## Features

- Menu with categories (deals, burgers, pizza, wraps, sides, drinks)
- Cart with several items, delivery or pickup, order tracking by code
- Staff panel: add/remove items, mark sold out, order board with status updates

## Try it on your computer (no AWS needed)

```bash
python local/server.py
```

Open http://localhost:8000, unlock Staff with `local-admin-token`, then click **Load sample menu**.
Data is lost when you stop the server.

## Routes

- Public: `GET /api/menu`, `POST /api/orders`, `GET /api/status/{code}`
- Staff (header `x-admin-token`): `GET /api/session`, `GET /api/orders`, `POST /api/progress`,
  `POST /api/menu`, `POST /api/menu/sample`, `POST /api/menu/availability`, `DELETE /api/menu/{id}`

## Test and deploy

Needs Node.js, Python 3.12 and, to deploy, configured AWS credentials.

```bash
npm install
npm run build
npm test
npm run test:lambda
npx cdk bootstrap -c adminToken=<your-secret>   # first time only
npx cdk deploy fastfood-shop-stack -c adminToken=<your-secret>
```

The token must be at least 12 characters. The deploy prints `AppUrl`.
Delivery fee is Rs 150 by default; change it with `-c deliveryFee=200`.

## Before using it for real

- Cash only; no online payment.
- No rate limit or customer verification, so anyone with the link can place fake orders.
- The shop name, sample dishes and prices are placeholders.
