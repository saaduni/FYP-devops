#!/usr/bin/env python3
"""
Test GitHub App Configuration

Verifies:
1. Environment variables are set
2. Private key is valid
3. Can generate JWT
4. Can get installation token (if installation_id provided)
"""

import sys
import os
import time

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv
load_dotenv()


def test_env_vars():
    """Check if required environment variables are set."""
    print("=" * 60)
    print("1. Checking Environment Variables")
    print("=" * 60)
    
    app_id = os.getenv("GITHUB_APP_ID")
    private_key = os.getenv("GITHUB_APP_PRIVATE_KEY")
    
    if not app_id:
        print("❌ GITHUB_APP_ID not set")
        return False
    else:
        print(f"✓ GITHUB_APP_ID: {app_id}")
    
    if not private_key:
        print("❌ GITHUB_APP_PRIVATE_KEY not set")
        return False
    else:
        key_preview = private_key[:50] + "..." if len(private_key) > 50 else private_key
        print(f"✓ GITHUB_APP_PRIVATE_KEY: {key_preview}")
        
        # Check if it's base64 or raw PEM
        if private_key.startswith("-----BEGIN"):
            print("  → Format: Raw PEM")
        elif private_key.startswith("LS0tLS"):
            print("  → Format: Base64 encoded")
        else:
            print("  ⚠ Format: Unknown (might be invalid)")
    
    return True


def test_jwt_generation():
    """Test JWT generation."""
    print("\n" + "=" * 60)
    print("2. Testing JWT Generation")
    print("=" * 60)
    
    try:
        from core.services.github_app_service import GitHubAppService
        
        service = GitHubAppService()
        jwt_token = service.generate_jwt()
        
        print(f"✓ JWT generated successfully")
        print(f"  Token preview: {jwt_token[:50]}...")
        
        # Decode to check claims
        import jwt as pyjwt
        decoded = pyjwt.decode(jwt_token, options={"verify_signature": False})
        print(f"  Issuer (App ID): {decoded.get('iss')}")
        print(f"  Issued at: {decoded.get('iat')}")
        print(f"  Expires at: {decoded.get('exp')}")
        
        return True
        
    except ImportError as e:
        print(f"❌ Missing dependency: {e}")
        print("   Run: pip install pyjwt cryptography")
        return False
    except Exception as e:
        print(f"❌ JWT generation failed: {e}")
        return False


def test_installation_token(installation_id=None):
    """Test getting installation token."""
    print("\n" + "=" * 60)
    print("3. Testing Installation Token")
    print("=" * 60)
    
    if not installation_id:
        print("⚠ No installation_id provided, skipping")
        print("  To test: python test_github_app.py <installation_id>")
        return True
    
    try:
        import asyncio
        from core.services.github_app_service import GitHubAppService
        
        async def get_token():
            service = GitHubAppService()
            token = await service.get_installation_token(installation_id)
            return token
        
        token = asyncio.run(get_token())
        
        if token:
            print(f"✓ Installation token retrieved successfully")
            print(f"  Token preview: {token[:20]}...")
            return True
        else:
            print(f"❌ Failed to get installation token")
            print(f"   Possible reasons:")
            print(f"   - Installation ID is invalid")
            print(f"   - App not installed on any repos")
            print(f"   - Private key doesn't match the app")
            return False
            
    except Exception as e:
        print(f"❌ Installation token test failed: {e}")
        return False


def test_api_connection():
    """Test connection to GitHub API."""
    print("\n" + "=" * 60)
    print("4. Testing GitHub API Connection")
    print("=" * 60)
    
    try:
        import asyncio
        import httpx
        from core.services.github_app_service import GitHubAppService
        
        async def test_api():
            service = GitHubAppService()
            jwt_token = service.generate_jwt()
            
            async with httpx.AsyncClient(timeout=10) as client:
                # Test app info endpoint
                resp = await client.get(
                    "https://api.github.com/app",
                    headers={
                        "Authorization": f"Bearer {jwt_token}",
                        "Accept": "application/vnd.github+json",
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    print(f"✓ Connected to GitHub API")
                    print(f"  App name: {data.get('name')}")
                    print(f"  App slug: {data.get('slug')}")
                    print(f"  Owner: {data.get('owner', {}).get('login')}")
                    return True
                else:
                    print(f"❌ GitHub API error: {resp.status_code}")
                    print(f"   Response: {resp.text[:200]}")
                    return False
        
        return asyncio.run(test_api())
        
    except Exception as e:
        print(f"❌ API connection test failed: {e}")
        return False


def main():
    print("\n🔍 GitHub App Configuration Test\n")
    
    installation_id = sys.argv[1] if len(sys.argv) > 1 else None
    
    results = []
    
    # Run tests
    results.append(("Environment Variables", test_env_vars()))
    results.append(("JWT Generation", test_jwt_generation()))
    results.append(("API Connection", test_api_connection()))
    results.append(("Installation Token", test_installation_token(installation_id)))
    
    # Summary
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    
    for name, passed in results:
        status = "✓" if passed else "❌"
        print(f"{status} {name}")
    
    all_passed = all(result[1] for result in results if result[0] != "Installation Token")
    
    if all_passed:
        print("\n✅ GitHub App is configured correctly!")
        if not installation_id:
            print("\nNext steps:")
            print("1. Have a user install the app on their repos")
            print("2. Get the installation_id from the callback")
            print("3. Run: python test_github_app.py <installation_id>")
    else:
        print("\n❌ Configuration issues found. Please fix the errors above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
