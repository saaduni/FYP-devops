#!/usr/bin/env python3
"""
Script to delete all applications for a specific user.

Usage:
    python delete_user_applications.py <user_id> [--dry-run]

Example:
    python delete_user_applications.py xyTPViplH3SpSJoZiNEYjDrvdAx2 --dry-run
    python delete_user_applications.py xyTPViplH3SpSJoZiNEYjDrvdAx2
"""

import sys
import os
import asyncio
import argparse

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import boto3
from core.database.firebase import initialize_app, initialize_store
from core.services.cleanup_service import CleanupService


async def delete_user_applications(user_id: str, dry_run: bool = False):
    """
    Delete all applications for a specific user.
    
    Args:
        user_id: The user ID to delete applications for
        dry_run: If True, only show what would be deleted without actually deleting
    """
    print(f"{'[DRY RUN] ' if dry_run else ''}Deleting applications for user: {user_id}")
    print("=" * 60)
    
    # Initialize Firebase
    initialize_app()
    
    # Initialize Firestore
    db = initialize_store()
    
    # Get all applications for this user
    apps_ref = db.collection("applications").where("user_id", "==", user_id)
    apps = list(apps_ref.stream())
    
    if not apps:
        print(f"✓ No applications found for user {user_id}")
        return
    
    print(f"Found {len(apps)} application(s) to delete:\n")
    
    # Resolve user's AWS account ID from Firestore
    user_doc = db.collection("users").document(user_id).get()
    aws_account_id = None
    if user_doc.exists:
        aws_account_id = user_doc.to_dict().get("aws_account_id")

    # Initialize AWS session for cleanup
    session = None
    cleanup_service = None
    
    if not dry_run and aws_account_id:
        try:
            from core.services.aws_account_service import AWSAccountService
            aws_service = AWSAccountService()
            session = aws_service.assume_user_account_role(aws_account_id)
            cleanup_service = CleanupService(session)
            print(f"✓ AWS session initialized for account {aws_account_id}\n")
        except Exception as e:
            print(f"⚠ Could not initialize AWS session: {e}")
            print(f"  Will only delete Firestore records\n")
    elif not dry_run:
        print(f"⚠ User {user_id} has no aws_account_id; skipping AWS cleanup\n")
    
    # Process each application
    deleted_count = 0
    failed_count = 0
    
    for app_doc in apps:
        app_data = app_doc.to_dict()
        app_id = app_doc.id
        app_name = app_data.get('name', 'Unknown')
        
        print(f"{'[DRY RUN] ' if dry_run else ''}Processing: {app_name} ({app_id})")
        
        if dry_run:
            print(f"  Would delete:")
            print(f"    - Firestore document: applications/{app_id}")
            print(f"    - Firestore subcollections: codeAnalysis, deployments, environments")
            if app_data.get('deployment_type'):
                print(f"    - AWS resources (type: {app_data.get('deployment_type')})")
            print()
            deleted_count += 1
            continue
        
        try:
            # Delete AWS resources if deployment exists
            if cleanup_service and app_data.get('deployment_type'):
                deployment_type = app_data.get('deployment_type')
                resources = app_data.get('resources', {})
                
                print(f"  → Cleaning up AWS resources ({deployment_type})...")
                try:
                    cleanup_result = await cleanup_service.cleanup_application(
                        app_id=app_id,
                        deployment_type=deployment_type,
                        resources=resources
                    )
                    
                    deleted = len(cleanup_result.get('deleted_resources', []))
                    failed = len(cleanup_result.get('failed_resources', []))
                    
                    if deleted > 0:
                        print(f"  ✓ Deleted {deleted} AWS resource(s)")
                    if failed > 0:
                        print(f"  ⚠ Failed to delete {failed} AWS resource(s)")
                        
                except Exception as e:
                    print(f"  ⚠ AWS cleanup error: {e}")
            
            # Delete Firestore subcollections
            print(f"  → Deleting Firestore data...")
            
            # Delete code analysis
            analysis_docs = db.collection("applications").document(app_id).collection("codeAnalysis").stream()
            for doc in analysis_docs:
                doc.reference.delete()
            
            # Delete deployments
            deployment_docs = db.collection("deployments").where("app_id", "==", app_id).stream()
            for doc in deployment_docs:
                doc.reference.delete()
            
            # Delete environments
            env_docs = db.collection("applications").document(app_id).collection("environments").stream()
            for doc in env_docs:
                doc.reference.delete()
            
            # Delete main application document
            db.collection("applications").document(app_id).delete()
            
            print(f"  ✓ Deleted application: {app_name}\n")
            deleted_count += 1
            
        except Exception as e:
            print(f"  ✗ Failed to delete {app_name}: {e}\n")
            failed_count += 1
    
    # Summary
    print("=" * 60)
    print(f"{'[DRY RUN] ' if dry_run else ''}Summary:")
    print(f"  Total applications: {len(apps)}")
    print(f"  {'Would delete' if dry_run else 'Deleted'}: {deleted_count}")
    if not dry_run and failed_count > 0:
        print(f"  Failed: {failed_count}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Delete all applications for a specific user',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry run (show what would be deleted)
  python delete_user_applications.py xyTPViplH3SpSJoZiNEYjDrvdAx2 --dry-run
  
  # Actually delete
  python delete_user_applications.py xyTPViplH3SpSJoZiNEYjDrvdAx2
        """
    )
    
    parser.add_argument('user_id', help='User ID to delete applications for')
    parser.add_argument('--dry-run', action='store_true', 
                       help='Show what would be deleted without actually deleting')
    
    args = parser.parse_args()
    
    if not args.dry_run:
        confirm = input(f"\n⚠️  WARNING: This will DELETE ALL applications for user {args.user_id}\n"
                       f"   This action CANNOT be undone!\n\n"
                       f"   Type 'DELETE' to confirm: ")
        
        if confirm != 'DELETE':
            print("Aborted.")
            sys.exit(0)
        print()
    
    # Run async function
    asyncio.run(delete_user_applications(args.user_id, args.dry_run))


if __name__ == "__main__":
    main()
