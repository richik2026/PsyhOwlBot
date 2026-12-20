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

    def test_native_client_passthrough_and_legacy(self):
        from app.miniapp.voice_audio import PCMRateBridge
        pcm = b"\x01\x80\xff\x7f" * 441
        bridge = PCMRateBridge.from_yandex_session({}, 44100)
        self.assertIs(bridge.upstream(pcm), pcm)
        self.assertEqual(bridge.client_input_rate, 44100)
        self.assertEqual(PCMRateBridge.from_yandex_session({}).client_input_rate, 24000)
        self.assertIs(PCMRateBridge(16000, 24000, 16000).upstream(pcm), pcm)

    def test_streaming_resampling_matches_one_shot(self):
        from app.miniapp.voice_audio import PCMRateBridge
        import struct
        pcm = struct.pack("<4800h", *(i % 8192 - 4096 for i in range(4800)))
        whole = PCMRateBridge(44100, 44100, 48000).upstream(pcm)
        bridge = PCMRateBridge(44100, 44100, 48000)
        chunks = b"".join(bridge.upstream(pcm[i:i+1920]) for i in range(0, len(pcm), 1920))
        self.assertEqual(chunks, whole)

    def test_capture_rate_and_rate_scaled_limit(self):
        from app.miniapp.voice_audio import client_pcm_rate, valid_pcm_chunk
        self.assertEqual(client_pcm_rate(None), 24000)
        for rate in (16000, 24000, 44100, 48000):
            self.assertEqual(client_pcm_rate(rate), rate)
            self.assertTrue(valid_pcm_chunk(rate//25, rate*2*60, 60, rate))
            self.assertFalse(valid_pcm_chunk(rate//25, rate*2*100, 60, rate))
            self.assertFalse(valid_pcm_chunk(3, 3, 1, rate))
            self.assertFalse(valid_pcm_chunk(16002, 16002, 1, rate))
        for value in (True, 44100.0, "44100", 0, 96000, {}):
            with self.assertRaises(ValueError):
                client_pcm_rate(value)
