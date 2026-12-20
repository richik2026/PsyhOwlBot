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


class PCMBridgeTests(unittest.TestCase):
    def test_native_agent_rates_and_streaming(self):
        from app.miniapp.voice_audio import PCMRateBridge
        bridge = PCMRateBridge.from_yandex_session({})
        self.assertEqual((bridge.input_rate, bridge.output_rate), (44100, 44100))
        frames = [bridge.upstream(bytes(960)) for _ in range(10)]
        self.assertLessEqual(abs(sum(map(len, frames))-17640), 4)
        out = [bridge.downstream(bytes(1764)) for _ in range(10)]
        self.assertLessEqual(abs(sum(map(len, out))-9600), 4)

    def test_negotiated_rate(self):
        from app.miniapp.voice_audio import PCMRateBridge
        bridge = PCMRateBridge.from_yandex_session({"audio": {
            "input": {"format": {"type":"audio/pcm","rate":16000}},
            "output": {"format": {"type":"audio/pcm","rate":24000}}}})
        self.assertEqual(bridge.input_rate, 16000)
        self.assertEqual(bridge.downstream(b"\x00\x00"), b"\x00\x00")
        with self.assertRaises(ValueError):
            PCMRateBridge.from_yandex_session({"audio":{"input":{"format":{"type":"audio/opus"}}}})

    def test_yandex_pcm_default_fields_and_aliases(self):
        from app.miniapp.voice_audio import PCMRateBridge
        bridge = PCMRateBridge.from_yandex_session({"audio": {
            "input": {"format": {"type": "pcm16", "rate": "44100"}},
            "output": {"format": {"type": None, "rate": None}}}})
        self.assertEqual((bridge.input_rate, bridge.output_rate), (44100, 44100))
        bridge = PCMRateBridge.from_yandex_session({"audio": {
            "input": {"format": "pcm16"},
            "output": {"format": {"type": "audio/pcm", "sample_rate": 16000}}}})
        self.assertEqual((bridge.input_rate, bridge.output_rate), (44100, 16000))
