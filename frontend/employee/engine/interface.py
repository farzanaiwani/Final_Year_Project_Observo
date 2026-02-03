"""
Interface definitions for the monitoring engine.
"""

from typing import Callable, Protocol
from .events import PhoneDetectedEvent, PhoneLostEvent, OcrKeywordDetectedEvent


# Handler type aliases
PhoneDetectedHandler = Callable[[PhoneDetectedEvent], None]
PhoneLostHandler = Callable[[PhoneLostEvent], None]
OcrKeywordHandler = Callable[[OcrKeywordDetectedEvent], None]


class MonitoringEngine(Protocol):
    """Protocol/interface for monitoring engines."""
    
    def start(self) -> None:
        """Start the monitoring engine."""
        ...
    
    def stop(self) -> None:
        """Stop the monitoring engine."""
        ...
    
    def is_running(self) -> bool:
        """Check if the engine is currently running."""
        ...
    
    def configure(
        self,
        interval_ms: int,
        conf_threshold: float,
        stable_frames_required: int,
    ) -> None:
        """Configure engine parameters."""
        ...
    
    def on_phone_detected(self, handler: PhoneDetectedHandler) -> None:
        """Register a handler for phone detection events."""
        ...
    
    def on_phone_lost(self, handler: PhoneLostHandler) -> None:
        """Register a handler for phone lost events."""
        ...
    
    def on_ocr_keyword(self, handler: OcrKeywordHandler) -> None:
        """Register a handler for OCR keyword detection events."""
        ...
    
    def set_monitored_apps(self, apps: list) -> None:
        """Set the list of monitored applications."""
        ...
    
    def set_monitored_docs(self, docs: list) -> None:
        """Set the list of monitored documents."""
        ...

