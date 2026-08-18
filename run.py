#!/usr/bin/env python3
"""
Simple run script for Riser Suite
"""

import sys
import subprocess

def main():
    print("=" * 60)
    print("Starting Riser Suite Application")
    print("=" * 60)
    print()
    
    try:
        subprocess.run([sys.executable, "main.py"], check=True)
    except KeyboardInterrupt:
        print("\nApplication stopped by user")
    except Exception as e:
        print(f"Error starting application: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
