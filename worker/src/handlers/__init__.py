"""Registers all RabbitMQ subscriber handlers as an import side effect.

`@broker.subscriber(...)` only wires a queue up once its decorated function has been
imported — `src/main.py` imports this package (rather than each submodule
individually) to bring every handler online in one place.
"""

from src.handlers import payment_dead, payment_new

__all__ = ["payment_dead", "payment_new"]
