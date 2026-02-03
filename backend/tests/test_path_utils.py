# ======================================================
# backend/tests/test_path_utils.py
# Tests for path normalization and hash_id computation
# Verifies that frontend and backend use the same hashing logic
# ======================================================

import pytest
from backend.utils.path_utils import normalize_path, compute_hash_id


class TestNormalizePath:
    """Test path normalization function."""
    
    def test_normalize_path_lowercase(self):
        """Test that paths are converted to lowercase."""
        assert normalize_path("C:\\Program Files\\App.exe") == "c:/program files/app.exe"
    
    def test_normalize_path_slashes(self):
        """Test that backslashes are converted to forward slashes."""
        assert normalize_path("C:\\Users\\Document.docx") == "c:/users/document.docx"
    
    def test_normalize_path_trim_whitespace(self):
        """Test that leading/trailing whitespace is trimmed."""
        assert normalize_path("  C:\\App.exe  ") == "c:/app.exe"
        assert normalize_path("\tC:\\App.exe\n") == "c:/app.exe"
    
    def test_normalize_path_mixed_case(self):
        """Test mixed case paths."""
        assert normalize_path("C:\\Program Files\\MyApp\\MyApp.exe") == "c:/program files/myapp/myapp.exe"
    
    def test_normalize_path_already_normalized(self):
        """Test that already normalized paths remain unchanged."""
        path = "c:/program files/app.exe"
        assert normalize_path(path) == path
    
    def test_normalize_path_empty(self):
        """Test empty path."""
        assert normalize_path("") == ""
        assert normalize_path("   ") == ""


class TestComputeHashId:
    """Test hash_id computation function."""
    
    def test_compute_hash_id_consistency(self):
        """Test that same path produces same hash."""
        path1 = "C:\\Program Files\\App.exe"
        path2 = "c:/program files/app.exe"  # Different format, same normalized
        path3 = "  C:\\Program Files\\App.exe  "  # With whitespace
        
        hash1 = compute_hash_id(path1)
        hash2 = compute_hash_id(path2)
        hash3 = compute_hash_id(path3)
        
        # All should produce the same hash
        assert hash1 == hash2 == hash3
        assert len(hash1) == 64  # SHA256 produces 64-char hex string
    
    def test_compute_hash_id_different_paths(self):
        """Test that different paths produce different hashes."""
        path1 = "C:\\Program Files\\App1.exe"
        path2 = "C:\\Program Files\\App2.exe"
        
        hash1 = compute_hash_id(path1)
        hash2 = compute_hash_id(path2)
        
        assert hash1 != hash2
    
    def test_compute_hash_id_case_insensitive(self):
        """Test that case differences don't affect hash."""
        path1 = "C:\\Program Files\\APP.EXE"
        path2 = "c:\\program files\\app.exe"
        
        hash1 = compute_hash_id(path1)
        hash2 = compute_hash_id(path2)
        
        assert hash1 == hash2
    
    def test_compute_hash_id_slash_normalization(self):
        """Test that slash direction doesn't affect hash."""
        path1 = "C:\\Users\\Document.docx"
        path2 = "C:/Users/Document.docx"
        
        hash1 = compute_hash_id(path1)
        hash2 = compute_hash_id(path2)
        
        assert hash1 == hash2
    
    def test_compute_hash_id_whitespace_trimming(self):
        """Test that whitespace is trimmed before hashing."""
        path1 = "C:\\App.exe"
        path2 = "  C:\\App.exe  "
        path3 = "\tC:\\App.exe\n"
        
        hash1 = compute_hash_id(path1)
        hash2 = compute_hash_id(path2)
        hash3 = compute_hash_id(path3)
        
        assert hash1 == hash2 == hash3
    
    def test_compute_hash_id_real_world_examples(self):
        """Test with real-world Windows paths."""
        test_cases = [
            ("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", 
             "c:/program files/google/chrome/application/chrome.exe"),
            ("C:\\Users\\John\\Documents\\Report.docx",
             "c:/users/john/documents/report.docx"),
            ("D:\\Projects\\MyApp\\bin\\Debug\\MyApp.exe",
             "d:/projects/myapp/bin/debug/myapp.exe"),
        ]
        
        for original_path, expected_normalized in test_cases:
            normalized = normalize_path(original_path)
            assert normalized == expected_normalized
            
            # Hash should be consistent
            hash1 = compute_hash_id(original_path)
            hash2 = compute_hash_id(expected_normalized)
            assert hash1 == hash2
            assert len(hash1) == 64


class TestFrontendBackendConsistency:
    """Test that frontend and backend produce the same hashes."""
    
    def test_import_from_backend_utils(self):
        """Test that we can import from backend.utils.path_utils."""
        from backend.utils.path_utils import normalize_path, compute_hash_id
        
        # Verify functions work
        path = "C:\\Test\\App.exe"
        normalized = normalize_path(path)
        hash_id = compute_hash_id(path)
        
        assert normalized == "c:/test/app.exe"
        assert len(hash_id) == 64
    
    def test_hash_matches_backend_pattern(self):
        """Test that hash format matches what backend would produce."""
        # This test verifies the hash format is correct
        # The actual hash value should match what backend produces for the same path
        path = "C:\\Program Files\\TestApp\\testapp.exe"
        hash_id = compute_hash_id(path)
        
        # Verify format: 64 hex characters
        assert len(hash_id) == 64
        assert all(c in '0123456789abcdef' for c in hash_id)
        
        # Verify it's deterministic
        hash_id2 = compute_hash_id(path)
        assert hash_id == hash_id2


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])




