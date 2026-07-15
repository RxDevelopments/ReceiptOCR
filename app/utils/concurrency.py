import asyncio
import logging

logger = logging.getLogger("app.concurrency")

class ConcurrencyManager:
    def __init__(self, max_concurrent: int, max_queue: int):
        self.max_concurrent = max_concurrent
        self.max_queue = max_queue
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.lock = asyncio.Lock()
        self.active_and_waiting = 0

    async def enter_pipeline(self) -> bool:
        async with self.lock:
            allowed_slots = self.max_concurrent + self.max_queue
            if self.active_and_waiting >= allowed_slots:
                logger.warning(
                    f"Local OCR pipeline limit exceeded. Active/waiting: {self.active_and_waiting}, "
                    f"Max allowed: {allowed_slots} (Concurrent: {self.max_concurrent}, Queue: {self.max_queue})"
                )
                return False
            self.active_and_waiting += 1
            logger.info(
                f"Entered local OCR pipeline. Active/waiting: {self.active_and_waiting}/{allowed_slots}"
            )
            return True

    async def exit_pipeline(self):
        async with self.lock:
            self.active_and_waiting = max(0, self.active_and_waiting - 1)
            logger.info(
                f"Exited local OCR pipeline. Active/waiting remaining: {self.active_and_waiting}"
            )
