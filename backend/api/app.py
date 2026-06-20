"""
Wrapper to properly configure Python path before loading main app.
Use this with uvicorn: uvicorn app:app
"""
import sys
from pathlib import Path

# Add required paths
api_dir = Path(__file__).resolve().parent
backend_dir = api_dir.parent

sys.path.insert(0, str(api_dir))
sys.path.insert(0, str(backend_dir))

# Now import the actual app
from main import app

__all__ = ['app']
