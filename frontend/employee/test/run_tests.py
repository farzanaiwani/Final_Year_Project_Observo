"""
Simple test runner for employee agent tests.
Run with: python -m frontend.employee.test.run_tests
"""
import sys
import os

# Add project root to path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
sys.path.insert(0, project_root)


def main():
    import pytest
    
    # Run all tests in the test directory
    test_dir = os.path.dirname(__file__)
    
    # Pytest arguments
    args = [
        test_dir,
        "-v",           # Verbose output
        "--tb=short",   # Short traceback
        "-q",           # Quiet mode for cleaner output
    ]
    
    # Add any command-line arguments
    args.extend(sys.argv[1:])
    
    # Run pytest
    exit_code = pytest.main(args)
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

