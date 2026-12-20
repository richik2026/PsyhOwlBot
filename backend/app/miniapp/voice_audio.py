"""Preserve ordered audio through short quota renewals without bypassing admission."""
async def forward_budgeted_audio(ready, send, payload, lock=None):
    """Wait for a paid reservation. The caller cancels us when the session ends.

    No separate unbounded queue is allocated: the receiving WebSocket's bounded
    flow control supplies backpressure while renewal is in progress.
    """
    while True:
        await ready.wait()
        if lock is None:
            if ready.is_set():
                await send(payload)
                return
        else:
            async with lock:
                # The reservation could have expired while waiting for the lock.
                # Never hold this lock while waiting for the next reservation.
                if ready.is_set():
                    await send(payload)
                    return


# Production image uses Python 3.12. Convert streaming PCM16, not individual
# independent fragments: ratecv state preserves the sample phase.
class PCMRateBridge:
    def __init__(self, input_rate, output_rate):
        self.input_rate = input_rate
        self.output_rate = output_rate
        self.up_state = self.down_state = None

    @staticmethod
    def from_yandex_session(session):
        audio = session.get("audio") or {}
        rates = []
        for direction in ("input", "output"):
            fmt = (audio.get(direction) or {}).get("format") or {}
            rate = fmt.get("rate", 44100)
            if fmt.get("type", "audio/pcm") != "audio/pcm" or type(rate) is not int or not 8000 <= rate <= 48000:
                raise ValueError("Unsupported PCM format")
            rates.append(rate)
        return PCMRateBridge(*rates)

    def upstream(self, pcm):
        if self.input_rate == 24000:
            return pcm
        import audioop
        data, self.up_state = audioop.ratecv(pcm, 2, 1, 24000, self.input_rate, self.up_state)
        return data

    def downstream(self, pcm):
        if self.output_rate == 24000:
            return pcm
        import audioop
        data, self.down_state = audioop.ratecv(pcm, 2, 1, self.output_rate, 24000, self.down_state)
        return data
