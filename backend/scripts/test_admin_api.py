"""
Test Admin API Endpoints

This script tests if the admin API endpoints are accessible.
"""

import requests
import json
from datetime import datetime

API_BASE = "http://localhost:8000/api"

def test_health():
    """Test if backend is running"""
    try:
        response = requests.get("http://localhost:8000/health")
        if response.status_code == 200:
            print("✓ Backend is running")
            return True
        else:
            print(f"✗ Backend health check failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"✗ Backend is not running: {str(e)}")
        return False


def test_admin_tenants():
    """Test admin tenants endpoint"""
    try:
        response = requests.get(f"{API_BASE}/admin/tenants")
        print(f"\nGET /api/admin/tenants")
        print(f"Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✓ Success - Found {data.get('total', 0)} tenants")
            return True
        elif response.status_code == 401:
            print("✗ Unauthorized - Admin authentication required")
            print("Note: This is expected if not logged in as admin")
            return True  # Expected behavior
        else:
            print(f"✗ Failed: {response.text}")
            return False
            
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        return False


def test_admin_summary():
    """Test admin resources summary endpoint"""
    try:
        response = requests.get(f"{API_BASE}/admin/resources/summary")
        print(f"\nGET /api/admin/resources/summary")
        print(f"Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✓ Success")
            print(json.dumps(data, indent=2))
            return True
        elif response.status_code == 401:
            print("✗ Unauthorized - Admin authentication required")
            return True  # Expected behavior
        else:
            print(f"✗ Failed: {response.text}")
            return False
            
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        return False


def main():
    print("=" * 60)
    print("TESTING ADMIN API ENDPOINTS")
    print("=" * 60)
    
    # Test backend health
    if not test_health():
        print("\n⚠ Backend is not running. Start it with:")
        print("  cd backend/api")
        print("  uvicorn main:app --reload --host 0.0.0.0 --port 8000")
        return
    
    # Test admin endpoints
    test_admin_tenants()
    test_admin_summary()
    
    print("\n" + "=" * 60)
    print("TESTING COMPLETE")
    print("=" * 60)
    print("\nNote: 401 Unauthorized is expected if not logged in as admin")
    print("The important thing is that the endpoints are accessible (not 404)")


if __name__ == "__main__":
    main()
