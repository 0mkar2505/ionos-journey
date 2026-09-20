#!/usr/bin/env python3
"""
Root entrypoint for Iono's Journey.
Allows running `python main.py` directly from the repository root.
"""
import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.main import start_game

if __name__ == "__main__":
    start_game()
