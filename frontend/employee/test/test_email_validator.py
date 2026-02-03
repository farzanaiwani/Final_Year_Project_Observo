"""
Tests for email_validator.py - Simple, focused tests for email validation.
"""
import pytest
from frontend.employee.utils.email_validator import validate_email, sanitize_email


class TestValidateEmail:
    """Test validate_email function."""
    
    def test_valid_email_simple(self):
        """Test basic valid email."""
        is_valid, error = validate_email("user@example.com")
        assert is_valid is True
        assert error is None
    
    def test_valid_email_with_dots(self):
        """Test valid email with dots in local part."""
        is_valid, error = validate_email("john.doe@example.com")
        assert is_valid is True
        assert error is None
    
    def test_valid_email_with_plus(self):
        """Test valid email with plus sign."""
        is_valid, error = validate_email("user+tag@example.com")
        assert is_valid is True
        assert error is None
    
    def test_valid_email_subdomain(self):
        """Test valid email with subdomain."""
        is_valid, error = validate_email("user@mail.example.com")
        assert is_valid is True
        assert error is None
    
    def test_invalid_email_empty(self):
        """Test empty email."""
        is_valid, error = validate_email("")
        assert is_valid is False
        assert error is not None
    
    def test_invalid_email_none(self):
        """Test None email."""
        is_valid, error = validate_email(None)
        assert is_valid is False
        assert error is not None
    
    def test_invalid_email_no_at(self):
        """Test email without @ symbol."""
        is_valid, error = validate_email("userexample.com")
        assert is_valid is False
        assert "@" in error
    
    def test_invalid_email_multiple_at(self):
        """Test email with multiple @ symbols."""
        is_valid, error = validate_email("user@@example.com")
        assert is_valid is False
    
    def test_invalid_email_no_domain(self):
        """Test email without domain."""
        is_valid, error = validate_email("user@")
        assert is_valid is False
    
    def test_invalid_email_no_tld(self):
        """Test email without top-level domain."""
        is_valid, error = validate_email("user@example")
        assert is_valid is False
    
    def test_invalid_email_consecutive_dots(self):
        """Test email with consecutive dots."""
        is_valid, error = validate_email("user..name@example.com")
        assert is_valid is False
        assert "consecutive" in error.lower()
    
    def test_invalid_email_leading_dot_local(self):
        """Test email with leading dot in local part."""
        is_valid, error = validate_email(".user@example.com")
        assert is_valid is False
    
    def test_invalid_email_trailing_dot_local(self):
        """Test email with trailing dot in local part."""
        is_valid, error = validate_email("user.@example.com")
        assert is_valid is False
    
    def test_invalid_email_too_long(self):
        """Test email that exceeds length limit."""
        long_email = "a" * 250 + "@example.com"
        is_valid, error = validate_email(long_email)
        assert is_valid is False
        assert "long" in error.lower()
    
    def test_invalid_email_dangerous_chars(self):
        """Test email with dangerous characters."""
        dangerous_emails = [
            "user<script>@example.com",
            "user>@example.com",
            "user\"@example.com",
            "user'@example.com",
        ]
        for email in dangerous_emails:
            is_valid, error = validate_email(email)
            assert is_valid is False
    
    def test_email_with_whitespace_trimmed(self):
        """Test that whitespace is trimmed."""
        is_valid, error = validate_email("  user@example.com  ")
        assert is_valid is True
        assert error is None


class TestSanitizeEmail:
    """Test sanitize_email function."""
    
    def test_sanitize_lowercase(self):
        """Test that email is converted to lowercase."""
        result = sanitize_email("USER@EXAMPLE.COM")
        assert result == "user@example.com"
    
    def test_sanitize_trim_whitespace(self):
        """Test that whitespace is trimmed."""
        result = sanitize_email("  user@example.com  ")
        assert result == "user@example.com"
    
    def test_sanitize_mixed(self):
        """Test mixed case and whitespace."""
        result = sanitize_email("  User@Example.COM  ")
        assert result == "user@example.com"
    
    def test_sanitize_empty(self):
        """Test empty email returns empty string."""
        result = sanitize_email("")
        assert result == ""
    
    def test_sanitize_none(self):
        """Test None email returns empty string."""
        result = sanitize_email(None)
        assert result == ""

