"""Watchdog-based file system monitoring for CodeLore."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable, Optional, Set

logger = logging.getLogger(__name__)

try:
    from watchdog.events import FileSystemEvent, FileSystemEventHandler  # type: ignore[import-untyped]
    from watchdog.observers import Observer  # type: ignore[import-untyped]
    _HAS_WATCHDOG = True
except ImportError:
    _HAS_WATCHDOG = False


class _ChangeHandler:
    """Handles file system events and notifies a callback."""

    def __init__(self, callback: Callable[[Path], None], extensions: Set[str]) -> None:
        self._callback = callback
        self._extensions = extensions

    def dispatch(self, event: object) -> None:
        if not _HAS_WATCHDOG:
            return
        from watchdog.events import FileSystemEvent  # type: ignore[import-untyped]
        if not isinstance(event, FileSystemEvent):
            return
        if event.is_directory:  # type: ignore[union-attr]
            return
        path = Path(event.src_path)  # type: ignore[union-attr]
        if path.suffix.lower() in self._extensions:
            self._callback(path)


class SourceWatcher:
    """
    Monitors source files for changes and calls a callback when they are modified.

    Usage::

        watcher = SourceWatcher(root, callback=my_callback)
        watcher.start()
        # ... do work ...
        watcher.stop()
    """

    SOURCE_EXTENSIONS = {
        ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".rb",
        ".java", ".c", ".cpp", ".h", ".hpp",
    }

    def __init__(
        self,
        root: Path,
        callback: Callable[[Path], None],
        extensions: Optional[Set[str]] = None,
    ) -> None:
        self._root = root
        self._callback = callback
        self._extensions = extensions or self.SOURCE_EXTENSIONS
        self._observer: Optional[object] = None
        self._started = False

    def start(self) -> None:
        """Start the file system watcher."""
        if not _HAS_WATCHDOG:
            logger.warning(
                "watchdog is not installed — file watching is disabled. "
                "Install with: pip install watchdog"
            )
            return

        from watchdog.observers import Observer  # type: ignore[import-untyped]
        from watchdog.events import FileSystemEventHandler  # type: ignore[import-untyped]

        handler = _ChangeHandler(self._callback, self._extensions)

        class _WatchdogBridge(FileSystemEventHandler):  # type: ignore[misc]
            def dispatch(bridge_self, event: object) -> None:  # noqa: N805
                handler.dispatch(event)

        self._observer = Observer()
        self._observer.schedule(  # type: ignore[union-attr]
            _WatchdogBridge(), str(self._root), recursive=True
        )
        self._observer.start()  # type: ignore[union-attr]
        self._started = True
        logger.info("File watcher started on %s", self._root)

    def stop(self) -> None:
        """Stop the file system watcher."""
        if self._observer and self._started:
            self._observer.stop()  # type: ignore[union-attr]
            self._observer.join()  # type: ignore[union-attr]
            self._started = False
            logger.info("File watcher stopped")
