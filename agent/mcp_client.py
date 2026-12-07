"""Narrow lifecycle adapter for the pinned Strands 1.65.0 MCP client."""
import sys

from strands.tools.mcp import MCPClient


class ManagedMCPClient(MCPClient):
    def stop(self, exc_type, exc_val, exc_tb):
        # Upstream schedules an async close coroutine even when initialization
        # has already ended the event loop. It is then never awaited. Signal
        # with a plain callback and join before using upstream's state reset.
        # Keep covered by failed-start and normal integration shutdown checks
        # when changing the pinned Strands dependency.
        if sys.is_finalizing():
            return
        thread = self._background_thread
        loop = self._background_thread_event_loop
        if thread is not None:
            if loop is not None and not loop.is_closed():
                def signal_close():
                    if self._close_future is not None and not self._close_future.done():
                        self._close_future.set_result(None)
                try:
                    loop.call_soon_threadsafe(signal_close)
                except RuntimeError:
                    pass  # The failed initialization has already closed its loop.
            thread.join()
            self._background_thread = None
        super().stop(exc_type, exc_val, exc_tb)
