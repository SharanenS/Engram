Incident: RelayGuard duplicate charge after retry
Component: RelayGuard
Mechanism: IDEMPOTENCY
Cause: A timeout retry created a second charge with a new request identity.
Constraint: Reuse the same idempotency key on every retry.
Recommendation: Preserve the original idempotency key on retries and review duplicate-charge behavior.
Stance: REQUIRED

Synthetic development evidence only. No customer data, real incident or production claim.
