"""
Thread-safe Async Task Dispatcher for CustomTkinter.
Ensures network requests (FastAPI calls) run on background daemon threads without blocking the UI,
while GUI updates execute safely on the main thread via queue, checking widget liveness.
"""
import logging
import queue
import threading
from typing import Callable, Any, Optional

logger = logging.getLogger("pharmacy.ui.async")

_gui_queue: queue.Queue = queue.Queue()
_root_window = None
_poll_after_id = None
_poll_active = False
_active_workers = 0


def init_async(root):
    """Initialize the GUI event pump on the root CustomTkinter window."""
    global _root_window, _poll_active
    _root_window = root
    _poll_active = True
    _poll_gui_queue()


def stop_async():
    """Stop polling cleanly and release queued widget references during window teardown."""
    global _poll_active, _poll_after_id, _root_window
    _poll_active = False
    if _root_window is not None and _poll_after_id is not None:
        try:
            _root_window.after_cancel(_poll_after_id)
        except Exception:
            pass
    _poll_after_id = None
    while True:
        try:
            _gui_queue.get_nowait()
        except queue.Empty:
            break
    _root_window = None


def _is_alive(widget) -> bool:
    if widget is None:
        return True
    try:
        return bool(widget.winfo_exists())
    except Exception:
        return False


def _poll_gui_queue():
    global _root_window, _poll_after_id, _poll_active
    if not _poll_active or _root_window is None:
        return
    try:
        if not _root_window.winfo_exists():
            _poll_active = False
            return
    except Exception:
        _poll_active = False
        return

    processed = 0
    while processed < 50:
        try:
            callback, widget, args, kwargs = _gui_queue.get_nowait()
        except queue.Empty:
            break

        processed += 1
        if not _is_alive(widget):
            continue
        try:
            callback(*args, **kwargs)
        except Exception as cb_exc:
            logger.exception("Unhandled exception in UI async callback %s: %s", getattr(callback, "__name__", callback), cb_exc)

    if _poll_active:
        delay = 35 if (processed > 0 or _active_workers > 0 or not _gui_queue.empty()) else 140
        try:
            _poll_after_id = _root_window.after(delay, _poll_gui_queue)
        except Exception:
            _poll_active = False


def dispatch_to_ui(callback: Callable[..., Any], *args, widget: Optional[Any] = None, **kwargs):
    """Safely schedule a callback onto the main Tk UI queue (never touches Tk from worker threads)."""
    if _poll_active:
        _gui_queue.put((callback, widget, args, kwargs))


def run_in_background(
    task_fn: Callable[[], Any],
    on_success: Callable[[Any], None],
    on_error: Optional[Callable[[Exception], None]] = None,
    widget: Optional[Any] = None,
):
    """
    Execute task_fn on a daemon background thread and dispatch on_success / on_error
    on the main Tk thread. Widget liveness is verified safely on the main thread
    inside _poll_gui_queue() right before executing callbacks.
    """
    global _active_workers
    _active_workers += 1

    def _worker():
        global _active_workers
        try:
            result = task_fn()
            _gui_queue.put((on_success, widget, (result,), {}))
        except Exception as exc:
            logger.warning("Background task failed: %s", exc)
            if on_error:
                _gui_queue.put((on_error, widget, (exc,), {}))
        finally:
            _active_workers = max(0, _active_workers - 1)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return thread
