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
YANDEX_PCM_RATE = 44100
CLIENT_PCM_RATES = frozenset((16000, 24000, 44100, 48000))


def client_pcm_rate(value):
    """Legacy Mini Apps omit this field and always send 24 kHz PCM16."""
    if value is None:
        return 24000
    if type(value) is not int or value not in CLIENT_PCM_RATES:
        raise ValueError("Unsupported client capture rate")
    return value


def valid_pcm_chunk(size, total, elapsed, rate):
    # 5% clock tolerance, plus three seconds of bounded startup/jitter allowance.
    return 0 < size <= 16000 and size % 2 == 0 and total <= (elapsed + 3) * rate * 2.1


def yandex_pcm_format(session, direction):
    audio = session.get("audio") or {}
    side = audio.get(direction) or {}
    fmt = side.get("format")
    # Explicitly request PCM16; some session serializers omit default fields
    # or represent a PCM format by its short name.
    if isinstance(fmt, str):
        fmt = {"type": fmt}
    if fmt is None:
        fmt = {}
    if not isinstance(fmt, dict):
        raise ValueError(f"{direction}: format object is {type(fmt).__name__}")
    kind = fmt.get("type") or "audio/pcm"
    rate = fmt.get("rate")
    if rate is None:
        rate = fmt.get("sample_rate")
    if rate is None:
        rate = YANDEX_PCM_RATE
    if isinstance(rate, str) and rate.isascii() and rate.isdigit() and len(rate) <= 6:
        rate = int(rate)
    normalized = kind.strip().lower() if isinstance(kind, str) else ""
    if normalized not in {"audio/pcm", "pcm", "pcm16", "pcm_s16le", "audio/pcm16"}:
        safe_kind = normalized if len(normalized) <= 32 and normalized.replace("/", "").replace("_", "").replace("-", "").isalnum() else "<unknown>"
        raise ValueError(f"{direction}: unsupported codec {safe_kind}")
    if type(rate) is not int or not 8000 <= rate <= 48000:
        safe_rate = rate if type(rate) is int else type(rate).__name__
        raise ValueError(f"{direction}: unsupported rate {safe_rate}")
    return rate


class PCMRateBridge:
    def __init__(self, input_rate, output_rate, client_input_rate=24000):
        self.client_input_rate = client_pcm_rate(client_input_rate)
        self.input_rate = input_rate
        self.output_rate = output_rate
        self.up_state = self.down_state = None

    @staticmethod
    def from_yandex_session(session, client_input_rate=24000):
        return PCMRateBridge(*(yandex_pcm_format(session, direction)
                               for direction in ("input", "output")), client_input_rate=client_input_rate)

    def upstream(self, pcm):
        if self.input_rate == self.client_input_rate:
            return pcm
        import audioop
        data, self.up_state = audioop.ratecv(pcm, 2, 1, self.client_input_rate, self.input_rate, self.up_state)
        return data

    def downstream(self, pcm):
        if self.output_rate == 24000:
            return pcm
        import audioop
        data, self.down_state = audioop.ratecv(pcm, 2, 1, self.output_rate, 24000, self.down_state)
        return data
