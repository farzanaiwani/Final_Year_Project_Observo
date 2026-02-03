#!/usr/bin/env python
"""
Test Runner Script for Backend API Tests
==========================================

This script provides a convenient way to run the test suite with various options.

Usage:
    python run_tests.py                  # Run all tests
    python run_tests.py -v               # Run with verbose output
    python run_tests.py tests/test_auth_routes.py  # Run specific test file
    python run_tests.py -k "auth"        # Run tests matching pattern
    python run_tests.py --cov            # Run with coverage report

Requirements:
    - All environment variables must be set (DATABASE_URL, AWS credentials, etc.)
    - Test database must be accessible
    - Admin user 'user@example.com' with password 'stringst' must exist in DB
"""

import sys
import subprocess
import os

def main():
    """Run pytest with appropriate configuration."""
    
    # Check if pytest is available
    try:
        import pytest
    except ImportError:
        print("❌ Error: pytest is not installed.")
        print("Install it with: pip install pytest pytest-asyncio")
        return 1
    
    # Build pytest command
    pytest_args = [
        "-v",  # Verbose output
        "--tb=short",  # Shorter traceback format
        "--strict-markers",  # Ensure all markers are defined
    ]
    
    # Add any command line arguments passed to this script
    if len(sys.argv) > 1:
        pytest_args.extend(sys.argv[1:])
    else:
        # Default: run all tests
        pytest_args.append("tests/")
    
    print("🧪 Running Backend API Tests...")
    print(f"📝 Command: pytest {' '.join(pytest_args)}")
    print("=" * 70)
    
    # Run pytest
    exit_code = pytest.main(pytest_args)
    
    print("=" * 70)
    if exit_code == 0:
        print("✅ All tests passed!")
    else:
        print(f"❌ Tests failed with exit code: {exit_code}")
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())


