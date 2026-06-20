#!/usr/bin/env python3
"""
Server startup script with proper path configuration and TLS support.
"""

import sys
import os
from pathlib import Path

# Add backend directory to Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

# Now import uvicorn and TLS config
import uvicorn
from api.core.security.tls_config import tls_config

if __name__ == "__main__":
    # Get TLS configuration
    ssl_config = tls_config.get_uvicorn_ssl_config()
    
    # Determine protocol and port
    if tls_config.is_production():
        protocol = "https"
        port = int(os.getenv("PORT", 8443))  # Default HTTPS port
        print(f"Starting server in PRODUCTION mode with TLS/SSL")
        print(f"Server will be available at: {protocol}://0.0.0.0:{port}")
    else:
        protocol = "http"
        port = int(os.getenv("PORT", 8000))
        print(f"Starting server in DEVELOPMENT mode (no TLS)")
        print(f"Server will be available at: {protocol}://0.0.0.0:{port}")
    
    print(f"API Documentation: {protocol}://0.0.0.0:{port}/api/docs")
    print()
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=not tls_config.is_production(),  # Disable reload in production
        reload_dirs=[str(Path(__file__).parent)] if not tls_config.is_production() else None,
        **ssl_config  # Add SSL configuration
    )

