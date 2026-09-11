import asyncio
import threading
from contextlib import suppress
from types import SimpleNamespace

from atlas.main import _cleanup_loop


def test_cleanup_does_not_block_loop_and_shutdown_waits(monkeypatch):
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def cleanup(app):
        started.set()
        release.wait(timeout=3)
        finished.set()

    monkeypatch.setattr("atlas.main._cleanup", cleanup)

    async def scenario():
        task = asyncio.create_task(_cleanup_loop(SimpleNamespace()))
        try:
            assert await asyncio.to_thread(started.wait, 1)
            assert not finished.is_set()
            task.cancel()
            await asyncio.sleep(0.01)
            assert not task.done()
        finally:
            release.set()
            with suppress(asyncio.CancelledError):
                await task
        assert finished.is_set()

    asyncio.run(scenario())
