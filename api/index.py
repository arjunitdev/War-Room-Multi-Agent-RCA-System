"""Vercel entry point. Vercel runs api/index.py as a Python function; it wraps the FastAPI app.

Keep this file's path as is: vercel.json routes /api/* here.
"""

import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel.app import app
from mangum import Mangum

# Wrap FastAPI app with Mangum for AWS Lambda/Vercel compatibility
handler = Mangum(app, lifespan="off")
