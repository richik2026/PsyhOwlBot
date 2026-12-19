import asyncio
import unittest
from unittest.mock import AsyncMock
from app.miniapp.voice_audio import forward_budgeted_audio

class BudgetAudioTests(unittest.IsolatedAsyncioTestCase):
    async def test_preserve_audio_during_renewal(self):
        ready = asyncio.Event()
        send = AsyncMock()
        task = asyncio.create_task(forward_budgeted_audio(ready, send, b'chunk'))
        await asyncio.sleep(0)
        send.assert_not_awaited()
        ready.set()
        await asyncio.wait_for(task, 1)
        send.assert_awaited_once_with(b'chunk')

    async def test_quota_exhaustion_cancels_waiter(self):
        ready = asyncio.Event()
        send = AsyncMock()
        task = asyncio.create_task(forward_budgeted_audio(ready, send, b'chunk'))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        send.assert_not_awaited()

    async def test_reservation_expiry_while_waiting_for_send_lock(self):
        ready = asyncio.Event()
        ready.set()
        lock = asyncio.Lock()
        await lock.acquire()
        send = AsyncMock()
        task = asyncio.create_task(forward_budgeted_audio(ready, send, b'chunk', lock))
        await asyncio.sleep(0)
        ready.clear()
        lock.release()
        await asyncio.sleep(0)
        # Meter may acquire lock to send the next balance update.
        async with lock:
            send.assert_not_awaited()
        ready.set()
        await asyncio.wait_for(task, 1)
        send.assert_awaited_once_with(b'chunk')
