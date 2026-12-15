# Synthetic incident: duplicate payment retries

This is fictional development data. It describes no real company or customer.

## Incident

The fictional payments service retried a request after a network timeout.
Two retries created duplicate records because they did not share an idempotency key.

## Resolution

Require an idempotency key and a tenant-scoped uniqueness constraint before
performing a payment side effect. Repeated requests return the existing result.

## Decision

Keep retry handling idempotent. A timeout does not prove that the first request
failed, and retrying without that safeguard can repeat the original side effect.

## Review status

Synthetic, unreviewed example. It is not evidence about a production system.
