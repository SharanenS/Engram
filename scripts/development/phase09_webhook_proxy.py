"""Start only the opt-in loopback webhook receiver; no .env access or tunnel."""

from engram.webhook_proxy import serve

if __name__ == "__main__":
    serve()
