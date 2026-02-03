#!/usr/bin/env python
"""
Convenience script to run UI tests with proper configuration
"""
import sys
import subprocess

def main():
    """Run UI tests with recommended settings"""
    print("=" * 70)
    print("🧪 Running PyQt5 + FastAPI UI Integration Tests")
    print("=" * 70)
    print()
    
    # Check if pytest is available
    try:
        import pytest
    except ImportError:
        print("❌ Error: pytest not installed")
        print("   Run: pip install pytest pytest-qt pytest-asyncio qasync PyQt5")
        return 1
    
    # Run pytest with recommended options
    cmd = [
        "pytest",
        "-v",                    # Verbose
        "--tb=short",            # Short traceback
        "--strict-markers",      # Strict marker validation
        "-m", "ui",              # Only UI tests
        "tests/ui/",             # UI test directory
    ]
    
    print(f"📝 Command: {' '.join(cmd)}")
    print("=" * 70)
    print()
    
    result = subprocess.run(cmd)
    
    print()
    print("=" * 70)
    if result.returncode == 0:
        print("✅ All UI tests passed!")
    else:
        print(f"❌ Tests failed with exit code: {result.returncode}")
    print("=" * 70)
    
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())

