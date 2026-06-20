#!/usr/bin/env python3
"""
Script to create admin user in Firebase.

Creates a user with:
- Email: admin@gmail.com
- Password: admin123
- is_admin: true flag in Firestore
"""

import sys
import os
from dotenv import load_dotenv

# Add parent directory to path
script_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(script_dir)
api_dir = os.path.join(backend_dir, 'api')
sys.path.insert(0, api_dir)

# Load environment variables from backend/api/.env
env_path = os.path.join(api_dir, '.env')
if os.path.exists(env_path):
    load_dotenv(dotenv_path=env_path)
    print(f"✓ Loaded environment from: {env_path}")
else:
    print(f"⚠ Warning: .env file not found at {env_path}")

from core.database.firebase import initialize_app, initialize_store
import firebase_admin
from firebase_admin import auth


def create_admin_user():
    """Create admin user in Firebase Auth and Firestore."""
    
    print("=" * 60)
    print("CREATING ADMIN USER")
    print("=" * 60)
    print()
    
    # Initialize Firebase app first
    initialize_app()
    
    # Initialize Firestore
    db = initialize_store()
    
    admin_email = "admin@gmail.com"
    admin_password = "admin123"
    
    try:
        # Check if user already exists
        try:
            existing_user = auth.get_user_by_email(admin_email)
            print(f"✓ Admin user already exists: {existing_user.uid}")
            user_id = existing_user.uid
            
        except auth.UserNotFoundError:
            # Create user in Firebase Auth
            print(f"→ Creating admin user in Firebase Auth...")
            user = auth.create_user(
                email=admin_email,
                password=admin_password,
                display_name="Admin User"
            )
            user_id = user.uid
            print(f"✓ Admin user created: {user_id}")
        
        # Set custom claims
        print(f"→ Setting admin custom claims...")
        auth.set_custom_user_claims(user_id, {'role': 'admin'})
        print(f"✓ Custom claims set")
        
        # Create/update Firestore document
        print(f"→ Creating Firestore document...")
        
        user_data = {
            'uid': user_id,
            'email': admin_email,
            'username': 'admin',
            'displayName': 'Admin User',
            'is_admin': True,
            'role': 'admin',
            'auth_provider': 'email',
            'status': 'active',
            'is_active': True,
            'is_verified': True,
            'email_verified': True,
            'subscription_tier': 'enterprise',
            'createdAt': firebase_admin.firestore.SERVER_TIMESTAMP,
            'updated_at': firebase_admin.firestore.SERVER_TIMESTAMP,
        }
        
        # Check if document exists
        user_doc = db.collection('users').document(user_id).get()
        
        if user_doc.exists:
            # Update existing document - preserve existing fields, add admin flags
            db.collection('users').document(user_id).update({
                'is_admin': True,
                'role': 'admin',
                'subscription_tier': 'enterprise',
                'updated_at': firebase_admin.firestore.SERVER_TIMESTAMP,
            })
            print(f"✓ Firestore document updated")
        else:
            # Create new document
            db.collection('users').document(user_id).set(user_data)
            print(f"✓ Firestore document created")
        
        print()
        print("=" * 60)
        print("ADMIN USER CREATED SUCCESSFULLY")
        print("=" * 60)
        print()
        print(f"Email: {admin_email}")
        print(f"Password: {admin_password}")
        print(f"User ID: {user_id}")
        print()
        print("You can now log in to the admin panel at:")
        print("http://localhost:3000/admin")
        print()
        
    except Exception as e:
        print(f"✗ Error creating admin user: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    create_admin_user()
