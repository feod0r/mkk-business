import asyncio
import logging

from src import (  # noqa: F401 — importing `handlers` registers the @broker.subscriber handlers
    handlers,
    outbox,
)
from src.broker import broker
from src.db import wait_for_db
from src.topology import declare_retry_topology

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    await wait_for_db()
    async with broker:
        await declare_retry_topology()
        await broker.start()
        logger.info("Consumer started, listening on payments.new (+ retry/DLQ topology)")
        await outbox.run()


if __name__ == "__main__":
    asyncio.run(main())
