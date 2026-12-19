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
