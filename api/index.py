"""Vercel serves the whole site through this one function (see vercel.json)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from wsgi import app  # noqa: E402,F401
