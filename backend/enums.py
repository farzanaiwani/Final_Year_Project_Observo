from enum import Enum

# MONITORING ASSET ENUMS (Pages 3 & 4)

class BlurringStatus(str, Enum):
    """Defines the possible states for screen blurring control."""
    enabled = "ENABLED"
    disabled = "DISABLED"

class AppCategory(str, Enum):
    """Categories specific to Applications (Page 3)."""
    browser = "BROWSER"
    productivity = "PRODUCTIVITY"
    communication = "COMMUNICATION"
    development = "DEVELOPMENT"
    social_media = "SOCIAL MEDIA"
    system = "SYSTEM"
    other = "OTHER"

class DocCategory(str, Enum):
    """Categories specific to Documents (Page 4)."""
    documentation = "DOCUMENTATION"
    project = "PROJECT"
    policy = "POLICY"
    legal = "LEGAL"
    technical = "TECHNICAL"
    finance = "FINANCE"



# OCR KEYWORD ENUMS (Page 5)

class KeywordType(str, Enum):
    """Defines the operational type of the keyword."""
    watermark = "WATERMARK"
    contextual = "CONTEXTUAL_KEYWORD"

class FP_source(str, Enum):
    """Source of the false positive trigger"""
    inline_confirmation = "inline_confirmation"
    ticket = "ticket"

# DETECTION & LOGS ENUMS (Pages 6 & 7)

class TriggerType(str, Enum):
    """Defines the source/type of the detection event (YOLO/MONITORING or OCR)."""
    ocr = "OCR"
    monitoring = "MONITORING LIST"


class ReviewStatus(str, Enum):
    NEW = "New"
    TRUE_POSITIVE = "True Positive"
    FALSE_POSITIVE = "False Positive"

from enum import Enum

class SeverityLevel(str, Enum):
    HIGH = "High"
    LOW = "Low"



# TICKET MANAGEMENT ENUMS (Page 8)

class TicketType(str, Enum):
    """Defines the type/category of a user-reported ticket."""
    general = "GENERAL"
    enquiry = "ENQUIRY"
    false_positive_report = "FALSPOSITIVE_REPORT"
    exception_request = "EXCEPTION_REQUEST"
    suggestion = "SUGGESTION"

class TicketStatus(str, Enum):
    """Defines the workflow status of a ticket."""
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED_CONFIRMED_VIOLATION = "RESOLVED_CONFIRMED_VIOLATION"
    RESOLVED_FALSE_POSITIVE = "RESOLVED_FALSE_POSITIVE"
    USER_WITHDREW = "USER_WITHDREW"
    NON_ACTIONABLE = "NON-ACTIONABLE"
    DUPLICATE = "DUPLICATE" 




class UserDepartment(str, Enum):
    """Defines the possible departments for users."""
    engineering = "Engineering"
    finance = "Finance"
    hr = "HR"
    sales = "Sales"
    it = "IT"
    marketing = "Marketing"

class UserAccountStatus(str, Enum):
    """Defines the administrative status of a user account."""
    enabled = "ENABLED"
    disabled = "DISABLED"

class UserSessionStatus(str, Enum):
    """Defines the live status of a user's monitoring session."""
    active = "ACTIVE"
    idle = "IDLE"
    offline = "OFFLINE"