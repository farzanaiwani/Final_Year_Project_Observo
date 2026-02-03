"""
Event classes for the monitoring engine.
"""

from enum import Enum
from typing import Optional
import numpy as np


class TriggerType(str, Enum):
    """Type of trigger that initiated monitoring."""
    MONITORED_APP = "MONITORED_APP"
    MONITORED_DOC = "MONITORED_DOC"
    OCR_KEYWORD = "OCR_KEYWORD"


class PhoneDetectedEvent:
    """Event emitted when a phone is detected.
    
    The webcam_frame is the exact numpy array (BGR format from OpenCV) that triggered
    the detection. This ensures the evidence matches what the YOLO model "saw".
    """
    
    def __init__(self, trigger_type: TriggerType, trigger_value: str, webcam_frame: Optional[np.ndarray] = None):
        self.trigger_type = trigger_type
        self.trigger_value = trigger_value
        self.webcam_frame = webcam_frame  # numpy array (BGR format) from cv2.VideoCapture
    
    def __repr__(self):
        frame_info = f"frame_shape={self.webcam_frame.shape}" if self.webcam_frame is not None else "frame=None"
        return f"PhoneDetectedEvent(trigger_type={self.trigger_type}, trigger_value={self.trigger_value}, {frame_info})"


class PhoneLostEvent:
    """Event emitted when phone detection is lost."""
    
    def __init__(self, trigger_type: TriggerType, trigger_value: str):
        self.trigger_type = trigger_type
        self.trigger_value = trigger_value
    
    def __repr__(self):
        return f"PhoneLostEvent(trigger_type={self.trigger_type}, trigger_value={self.trigger_value})"


class OcrKeywordDetectedEvent:
    """Event emitted when an OCR keyword is detected."""
    
    def __init__(self, keyword_text: str, keyword_id: Optional[int] = None):
        self.keyword_text = keyword_text
        self.keyword_id = keyword_id
    
    def __repr__(self):
        return f"OcrKeywordDetectedEvent(keyword_text={self.keyword_text}, keyword_id={self.keyword_id})"

