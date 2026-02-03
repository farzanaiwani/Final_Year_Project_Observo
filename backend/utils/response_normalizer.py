# ================================================================
# backend/utils/response_normalizer.py
# Centralized response normalization for legacy enum values
# ================================================================

def normalize_trigger_type(value: str) -> str:
    """
    Normalize legacy trigger_type values to match current API contract.
    
    Maps:
    - "MONITORED_APP" → "MONITORING LIST"
    - "MONITORED_DOC" → "MONITORING LIST"
    
    Args:
        value: Original trigger_type value
        
    Returns:
        Normalized trigger_type value
    """
    if value == "MONITORED_APP" or value == "MONITORED_DOC":
        return "MONITORING LIST"
    return value


def normalize_ticket_type(value: str) -> str:
    """
    Normalize legacy ticket_type values to match current API contract.
    
    Maps:
    - "FALSE_POSITIVE" → "FALSPOSITIVE_REPORT"
    
    Args:
        value: Original ticket_type value
        
    Returns:
        Normalized ticket_type value
    """
    if value == "FALSE_POSITIVE":
        return "FALSPOSITIVE_REPORT"
    return value


