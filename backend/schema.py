# ================================================================
# backend/schema.py
# Pydantic models for Endpoint DLP (Admin Backend)
# ================================================================

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, EmailStr, model_validator
from backend.enums import (
    BlurringStatus, AppCategory, DocCategory, KeywordType,
    TriggerType, ReviewStatus, TicketType, TicketStatus,
    UserAccountStatus, UserSessionStatus, FP_source
)

# ================================================================
# 1️⃣ ADMIN LOGIN / REGISTER
# ================================================================
class AdminRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, description="Password must be at least 8 characters")


class AdminLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AdminRead(BaseModel):
    admin_id: int
    full_name: str
    email: EmailStr
    created_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# 1.5️⃣ EMPLOYEE LOGIN / AUTHENTICATION
# ================================================================
class EmployeeLoginRequest(BaseModel):
    email: EmailStr
    password: str


class EmployeeLoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    requires_password_change: bool


class SilentLoginRequest(BaseModel):
    device_name: str
    email: Optional[EmailStr] = None


class RefreshTokenRequest(BaseModel):
    """Request to refresh access token using refresh token."""
    refresh_token: str


class PasswordChangeRequest(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=8, description="New password must be at least 8 characters")


class EmployeeProfileResponse(BaseModel):
    """Employee profile information (safe fields only, no password_hash)."""
    profile_id: int
    user_id: str
    full_name: Optional[str] = None
    email: str
    phone_number: Optional[str] = None
    department: Optional[str] = None
    job_position: Optional[str] = None
    device_name: Optional[str] = None
    account_status: Optional[str] = None
    requires_password_change: bool
    login_enabled: bool


# ================================================================
# 1.6️⃣ EMPLOYEE DASHBOARD
# ================================================================
class MonitoredAssetInfo(BaseModel):
    """Information about a monitored asset (app or document)."""
    hash_id: str
    asset_name: str
    file_path: str
    is_application: bool
    category: str
    last_heartbeat_at: Optional[str] = None


class DetectionHistoryItem(BaseModel):
    """Single detection log entry for dashboard."""
    log_id: int
    timestamp: Optional[str] = None
    device_name: Optional[str] = None
    asset_name: Optional[str] = None
    trigger_type: Optional[str] = None
    confidence_score: Optional[float] = None
    severity: Optional[str] = None
    review_status: Optional[str] = None
    detection_source: Optional[str] = None
    is_application: Optional[bool] = None
    category: Optional[str] = None


class TicketSummaryItem(BaseModel):
    """Ticket summary for dashboard."""
    ticket_id: int
    title: str
    category: str
    current_status: str
    created_at: Optional[str] = None
    closed_at: Optional[str] = None
    resolution_detail: Optional[str] = None


class EmployeeDashboardResponse(BaseModel):
    """Consolidated dashboard data for employee."""
    last_updated: str  # ISO format timestamp in Malaysian time (GMT+8)
    monitoring_status: str  # ACTIVE, IDLE, or OFFLINE
    recent_monitored_asset: Optional[MonitoredAssetInfo] = None
    detection_history: List[DetectionHistoryItem] = []
    open_tickets_summary: List[TicketSummaryItem] = []


# ================================================================
# 2️⃣ USER PROFILES & STATUS
# ================================================================
class UserSessionRead(BaseModel):
    device_name: str
    session_status: UserSessionStatus = Field(..., description="ACTIVE, IDLE, or OFFLINE")
    last_seen_ts: datetime

    class Config:
        from_attributes = True


class UserProfileRead(BaseModel):
    user_id: str
    full_name: str
    email: str
    phone_number: Optional[str] = None
    department: Optional[str] = None
    job_position: Optional[str] = None
    account_status: UserAccountStatus
    session_status: Optional[UserSessionRead]

    class Config:
        from_attributes = True


class UserProfileCreate(BaseModel):
    full_name: str
    email: str
    phone_number: Optional[str] = None
    department: Optional[str] = None
    job_position: Optional[str] = None
    device_name: Optional[str] = None
    account_status: Optional[str] = "Active"


class UserAccountStatusUpdate(BaseModel):
    user_id: str
    account_status: UserAccountStatus = Field(..., description="ENABLED or DISABLED")


class MonitoredAssetCreate(BaseModel):
    asset_name: str
    file_path: str
    is_application: bool
    category: str
    blur_enabled: BlurringStatus

@model_validator(mode="after")
def validate_category(self):
    """Ensure the category is valid depending on asset type."""
    cat = (self.category or "").strip().upper()
    self.category = cat

    if self.is_application:
        if cat not in [e.value for e in AppCategory]:
            raise ValueError(
                f"Invalid app category '{cat}'. Must be one of {[e.value for e in AppCategory]}"
            )
    else:
        if cat not in [e.value for e in DocCategory]:
            raise ValueError(
                f"Invalid document category '{cat}'. Must be one of {[e.value for e in DocCategory]}"
            )
    return self

class MonitoredAssetUpdate(BaseModel):
    hash_id: str = Field(..., description="Unique hash ID of the asset being updated")
    asset_name: Optional[str] = None
    file_path: Optional[str] = None
    is_application: Optional[bool] = None
    category: Optional[str] = None
    blur_enabled: Optional[BlurringStatus] = None

    @model_validator(mode="after")
    def validate_category_on_update(self):
        """
        Validate category only when both 'is_application' and 'category' are provided.
        Ensures consistency with AppCategory and DocCategory enums.
        """
        # Skip validation if category or is_application not supplied
        if self.category is None or self.is_application is None:
            return self

        cat = (self.category or "").strip().upper()
        self.category = cat

        # ✅ Validate based on type
        if self.is_application:
            valid_categories = [e.value for e in AppCategory]
            if cat not in valid_categories:
                raise ValueError(
                    f"Invalid app category '{cat}'. Must be one of {valid_categories}"
                )
        else:
            valid_categories = [e.value for e in DocCategory]
            if cat not in valid_categories:
                raise ValueError(
                    f"Invalid document category '{cat}'. Must be one of {valid_categories}"
                )
        return self


class MonitoredAssetRead(BaseModel):
    hash_id: str
    asset_name: str
    file_path: str
    category: str
    screen_blurring_status: bool
    is_application: bool
    created_by: int
    created_at: datetime
    updated_by: int
    last_updated: datetime

    class Config:
        from_attributes = True


class ExcludedAssetCreate(BaseModel):
    asset_name: str
    file_path: str


class ExcludedAssetRead(BaseModel):
    asset_name: str
    hash_id: str
    file_path: str
    is_application: bool
    created_by: int
    created_at: datetime

    class Config:
        from_attributes = True



class KeywordBase(BaseModel):
    keyword_text: str = Field(..., max_length=100)
    keyword_type: KeywordType


class KeywordCreate(KeywordBase):
    pass


class KeywordRead(KeywordBase):
    keyword_id: int
    created_at: datetime
    created_by: str

    class Config:
        from_attributes = True


class FalsePositiveKeywordRead(BaseModel):
    fp_id: int
    keyword_value: str
    category: str
    reported_by: str
    asset_name: str
    asset_type: str
    source: FP_source
    created_at: datetime

    class Config:
        from_attributes = True


class FalsePositiveKeywordDeleteResponse(BaseModel):
    status: str
    keyword_id: int


# ================================================================
# 6️⃣ HIGH-RISK USERS
# ================================================================
class HighRiskUserRead(BaseModel):
    user_id: str
    name: str
    department: Optional[str] = None
    contact_number: Optional[str] = None
    num_detections_30d: int
    last_detection_ts: Optional[datetime] = None


# ================================================================
# 7️⃣ DETECTION LOGS
# ================================================================
class DetectionLogCreate(BaseModel):
    user_id: str
    device_name: str
    hash_id: Optional[str] = None
    trigger_type: TriggerType
    confidence_score: float

class DetectionLogRead(DetectionLogCreate):
    log_id: int
    user_name: str
    asset_name: Optional[str] = None
    timestamp: datetime
    review_status: ReviewStatus

    class Config:
        from_attributes = True


class DetectionReviewUpdate(BaseModel):
    review_status: ReviewStatus
    notes: Optional[str] = None


# ================================================================
# 8️⃣ TICKETS
# ================================================================
class UserTicketBase(BaseModel):
    subject: str = Field(..., max_length=255)
    description: str
    ticket_type: TicketType
    related_log_id: Optional[int] = None


class UserTicketCreate(UserTicketBase):
    pass


class UserTicketUpdate(BaseModel):
    status: TicketStatus


class UserTicketRead(BaseModel):
    ticket_id: int
    ticket_type: TicketType
    user_id: str
    user_name: str
    department: str
    status: TicketStatus
    ticket_age: float
    subject: str
    description: str
    created_at: datetime


class TicketConversationCreate(BaseModel):
    message_text: str


class TicketConversationRead(TicketConversationCreate):
    message_id: int
    sent_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# 9️⃣ SETTINGS MANAGEMENT
# ================================================================
class SettingsUpdate(BaseModel):
    setting_key: str
    setting_value: str


class SettingsRead(BaseModel):
    setting_key: str
    setting_value: str
    default_value: str
    last_updated_at: datetime


class SettingsBulkUpdate(BaseModel):
    updates: List[SettingsUpdate]


# ================================================================
# 🔟 EMPLOYEE TICKETS
# ================================================================
class EmployeeTicketCreate(BaseModel):
    """Request model for creating an employee ticket."""
    ticket_type: TicketType
    description: str = Field(..., min_length=10, description="Ticket description/issue (minimum 10 characters)")
    related_log_id: Optional[int] = Field(None, description="Optional detection log ID if ticket references a detection")


class EmployeeTicketResponse(BaseModel):
    """Response model for employee ticket list."""
    ticket_id: int
    ticket_type: Optional[str] = None
    status: str
    description: Optional[str] = None
    created_at: Optional[str] = None
    related_log_id: Optional[int] = None
    asset_name: Optional[str] = None
    trigger_type: Optional[str] = None
    severity: Optional[str] = None


class DetectionLogReference(BaseModel):
    """Reference to a detection log (for ticket creation)."""
    log_id: int
    asset_name: Optional[str] = None
    device_name: Optional[str] = None
    trigger_type: Optional[str] = None
    severity: Optional[str] = None
    review_status: Optional[str] = None
    timestamp: Optional[str] = None
    webcam_url: Optional[str] = None
    screen_url: Optional[str] = None
    is_application: Optional[bool] = None
    category: Optional[str] = None


class TicketConversationMessage(BaseModel):
    """Single message in a ticket conversation."""
    message_id: int
    sent_at: str
    message: str
    sender_name: str
    sender_type: str  # "ADMIN" or "USER"


class EmployeeTicketDetailResponse(BaseModel):
    """Full ticket details with conversation thread."""
    ticket_id: int
    ticket_type: str
    status: str
    description: str
    created_at: Optional[str] = None
    closed_at: Optional[str] = None
    resolution_detail: Optional[str] = None
    related_detection_log: Optional[DetectionLogReference] = None
    conversation_thread: List[TicketConversationMessage] = []


# ================================================================
# 1️⃣1️⃣ DASHBOARD
# ================================================================
class AlertBreakdown(BaseModel):
    ocr_alerts: int
    monitoring_alerts: int


class TopItem(BaseModel):
    name: str
    count: int


class DashboardDataRead(BaseModel):
    total_alerts: int
    alert_breakdown: AlertBreakdown
    users_in_monitoring: int
    total_users: int
    apps_in_monitoring: int
    total_apps: int
    docs_in_monitoring: int
    total_docs: int
    tickets_open: int
    tickets_open_4h_plus: int
    top_users_by_alert: List[TopItem]
    top_assets_by_alert: List[TopItem]
    top_ocr_keywords_triggered: List[TopItem]
    top_ocr_false_positives: List[TopItem]
    heatmap_data: List[dict]
    monthly_trend_data: List[dict]


# ================================================================
# 12️⃣ DEVICE INVENTORY & HEARTBEAT
# ================================================================
class DeviceRegister(BaseModel):
    """Register a new device/endpoint"""
    device_id: str = Field(..., description="Unique device identifier (UUID)")
    hostname: str = Field(..., description="Computer hostname")
    os_version: str = Field(..., description="OS version string")
    app_version: str = Field(..., description="DLP application version")
    ip_address: Optional[str] = None


class DeviceHeartbeat(BaseModel):
    """Device heartbeat ping"""
    device_id: str = Field(..., description="Device identifier")
    app_version: str = Field(..., description="Current app version")


class DeviceRead(BaseModel):
    """Device inventory record"""
    device_id: str
    hostname: str
    os_version: Optional[str] = None
    app_version: Optional[str] = None
    ip_address: Optional[str] = None
    last_seen: datetime
    status: str = Field(..., description="online or offline")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DeviceHeartbeatResponse(BaseModel):
    """Response for heartbeat request"""
    status: str = "ok"
    device_status: str = Field(..., description="online or offline")