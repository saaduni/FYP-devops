#!/usr/bin/env python3
"""Direct server startup with proper path configuration and TLS support."""
import asyncio
import sys
import os

# Configure paths BEFORE any imports - use relative paths
sys.path.insert(0, '..')  # Parent directory (backend)
sys.path.insert(0, '.')  # Current directory (backend/api) - must be FIRST

print(f"Python path configured:")
print(f"  - Current dir: {os.getcwd()}")
print(f"  - sys.path[0]: {sys.path[0]}")
print(f"  - sys.path[1]: {sys.path[1]}")
print()

if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    print("Windows selector event loop policy enabled")
    print()

# Import the app and TLS config
from main import app
from core.security.tls_config import tls_config

# Now run uvicorn with the app object
import uvicorn

if __name__ == "__main__":
    # Get TLS configuration
    ssl_config = tls_config.get_uvicorn_ssl_config()
    
    # Determine protocol and port
    if tls_config.is_production():
        protocol = "https"
        port = int(os.getenv("PORT", 8443))
        print(f"Starting server in PRODUCTION mode with TLS/SSL")
    else:
        protocol = "http"
        port = int(os.getenv("PORT", 8000))
        print(f"Starting server in DEVELOPMENT mode (no TLS)")
    
    print(f"Server bind address: {protocol}://0.0.0.0:{port}")
    print(f"Open locally at: {protocol}://127.0.0.1:{port}")
    print(f"API Documentation: {protocol}://127.0.0.1:{port}/api/docs")
    print()
    
    uvicorn.run(
        app,  # Pass the app object directly, not the string
        host="0.0.0.0",
        port=port,
        reload=False,
        **ssl_config  # Add SSL configuration
    )

