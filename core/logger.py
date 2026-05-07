"""Logging helpers for framework-wide and per-device logs."""

from __future__ import annotations

import logging
from pathlib import Path


DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(processName)s | %(name)s | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class LoggerManager:
    """Create and cache framework and device loggers."""

    def __init__(
        self,
        log_dir: str | Path = "logs",
        level: int = logging.INFO,
        log_format: str = DEFAULT_LOG_FORMAT,
        date_format: str = DEFAULT_DATE_FORMAT,
    ) -> None:
        self.log_dir = Path(log_dir)
        self.level = level
        self.log_format = log_format
        self.date_format = date_format
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def get_framework_logger(self) -> logging.Logger:
        """Return the shared framework logger."""
        logger = logging.getLogger("framework")
        self._configure_logger(
            logger,
            file_path=self.log_dir / "framework.log",
        )
        return logger

    def get_device_logger(self, serial: str) -> logging.Logger:
        """Return a logger dedicated to one device serial."""
        safe_serial = self._sanitize_serial(serial)
        logger = logging.getLogger(f"device.{safe_serial}")
        self._configure_logger(
            logger,
            file_path=self.log_dir / f"device_{safe_serial}.log",
        )
        return logger

    def close_logger(self, logger: logging.Logger) -> None:
        """Close and detach all handlers from a logger."""
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)

    def shutdown(self) -> None:
        """Close framework and device loggers managed by naming convention."""
        for logger_name in list(logging.Logger.manager.loggerDict.keys()):
            if logger_name == "framework" or logger_name.startswith("device."):
                logger = logging.getLogger(logger_name)
                self.close_logger(logger)

    def _configure_logger(self, logger: logging.Logger, file_path: Path) -> None:
        logger.setLevel(self.level)
        logger.propagate = False

        desired_path = file_path.resolve()
        for handler in list(logger.handlers):
            if isinstance(handler, logging.FileHandler):
                current_path = Path(handler.baseFilename).resolve()
                if current_path == desired_path:
                    return
                handler.close()
                logger.removeHandler(handler)

        file_handler = logging.FileHandler(file_path, encoding="utf-8")
        file_handler.setLevel(self.level)
        file_handler.setFormatter(logging.Formatter(self.log_format, self.date_format))
        logger.addHandler(file_handler)

    def _sanitize_serial(self, serial: str) -> str:
        return serial.replace(":", "_").replace("/", "_").replace("\\", "_")


_default_manager: LoggerManager | None = None


def configure_logging(log_dir: str | Path = "logs", level: int = logging.INFO) -> LoggerManager:
    """Configure the default logger manager used across the runtime."""
    global _default_manager
    _default_manager = LoggerManager(log_dir=log_dir, level=level)
    return _default_manager


def get_logger(name: str) -> logging.Logger:
    """Return a named logger without adding handlers."""
    return logging.getLogger(name)


def get_framework_logger() -> logging.Logger:
    """Return the configured framework logger."""
    manager = _default_manager or configure_logging()
    return manager.get_framework_logger()


def get_device_logger(serial: str) -> logging.Logger:
    """Return the configured device logger."""
    manager = _default_manager or configure_logging()
    return manager.get_device_logger(serial)


def shutdown_logging() -> None:
    """Close handlers for the default manager loggers."""
    global _default_manager
    if _default_manager is not None:
        _default_manager.shutdown()
        _default_manager = None
