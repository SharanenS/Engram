"""Synthetic fixture only. Deliberately removes the retry guard for a PR check."""


def charge(*, idempotency_key=None):
    return {"synthetic": True, "request_key": idempotency_key}


def retry_payment(retry_key):
    return charge()
