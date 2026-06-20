"""
Test admin tenants endpoint to verify data structure.
"""

import sys
import os
from dotenv import load_dotenv

# Add parent directory to path
script_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(script_dir)
api_dir = os.path.join(backend_dir, 'api')
sys.path.insert(0, api_dir)

# Load environment variables
env_path = os.path.join(api_dir, '.env')
load_dotenv(dotenv_path=env_path)

from core.services.admin_service import AdminService
from core.database.firebase import initialize_app
import asyncio
import json


async def test_list_tenants():
    """Test listing tenants."""
    print("=" * 60)
    print("TESTING ADMIN SERVICE - LIST TENANTS")
    print("=" * 60)
    print()
    
    # Initialize Firebase
    initialize_app()
    
    service = AdminService()
    
    try:
        tenants = await service.list_all_tenants()
        
        print(f"✓ Found {len(tenants)} tenant(s)")
        print()
        
        if tenants:
            print("First tenant structure:")
            print(json.dumps(tenants[0], indent=2, default=str))
            print()
            
            # Verify required fields
            required_fields = ['tenantId', 'name', 'email', 'status']
            first_tenant = tenants[0]
            
            print("Checking required fields:")
            for field in required_fields:
                if field in first_tenant:
                    print(f"  ✓ {field}: {first_tenant[field]}")
                else:
                    print(f"  ✗ {field}: MISSING")
            
            print()
            
            # Check if tenantId is a string
            if 'tenantId' in first_tenant:
                tenant_id = first_tenant['tenantId']
                if isinstance(tenant_id, str):
                    print(f"✓ tenantId is string: {tenant_id}")
                    print(f"✓ tenantId.slice(0, 8): {tenant_id[:8]}")
                else:
                    print(f"✗ tenantId is not string: {type(tenant_id)}")
        else:
            print("⚠ No tenants found")
            print("This is normal if no users have created AWS accounts yet")
        
        print()
        print("=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_list_tenants())
