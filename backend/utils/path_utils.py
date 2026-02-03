# ======================================================
# backend/utils/path_utils.py
# Path normalization and hash_id computation utilities
# Single source of truth for hash_id generation
# ======================================================

import hashlib


def normalize_path(file_path: str) -> str:
    """
    Normalize file paths before hashing to ensure consistent hash_id generation.
    Converts to lowercase, trims whitespace, and standardizes slashes.
    
    This is the single source of truth for path normalization.
    Used by both backend (when admin adds assets) and frontend (when tracking windows).
    
    Args:
        file_path: File path to normalize
    
    Returns:
        str: Normalized file path
    """
    return file_path.strip().replace("\\", "/").lower()


def compute_hash_id(file_path: str) -> str:
    """
    Compute hash_id from file path using SHA256.
    
    This is the single source of truth for hash_id computation.
    Used by both backend (when admin adds assets) and frontend (when tracking windows).
    
    Args:
        file_path: File path to hash
    
    Returns:
        str: 64-character hex hash (SHA256)
    """
    normalized = normalize_path(file_path)
    return hashlib.sha256(normalized.encode()).hexdigest()




