#!/usr/bin/env python3
"""
Check the analysis status for an application.
"""
import sys
import os

# Add the api directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

# Initialize Firebase
import firebase_admin
from firebase_admin import credentials, firestore

# Initialize Firebase if not already initialized
if not firebase_admin._apps:
    # Try to load credentials from environment or default location
    cred_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    if cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
    else:
        # Use default credentials
        firebase_admin.initialize_app()

from core.database.firebase import initialize_store

def check_status(app_id: str):
    """Check analysis status for an application."""
    db = initialize_store()
    app_doc = db.collection('applications').document(app_id).get()
    
    if not app_doc.exists:
        print(f"❌ Application {app_id} not found")
        return
    
    app_data = app_doc.to_dict()
    
    print(f"\n{'='*60}")
    print(f"Application: {app_data.get('name', 'Unknown')}")
    print(f"App ID: {app_id}")
    print(f"{'='*60}\n")
    
    print(f"Analysis Status: {app_data.get('analysis_status', 'NOT SET')}")
    print(f"Build ID: {app_data.get('analysis_build_id', 'N/A')}")
    print(f"Started At: {app_data.get('analysis_started_at', 'N/A')}")
    print(f"Completed At: {app_data.get('analysis_completed_at', 'N/A')}")
    print(f"Version: {app_data.get('codeAnalysisVersion', 'N/A')}")
    
    if app_data.get('analysis_error'):
        print(f"\n❌ Error: {app_data.get('analysis_error')}")
    
    if app_data.get('codeAnalysis'):
        print(f"\n✅ Analysis data exists")
        analysis = app_data.get('codeAnalysis')
        print(f"   Framework: {analysis.get('framework', 'Unknown')}")
        print(f"   Language: {analysis.get('language', 'Unknown')}")
    else:
        print(f"\n⚠️  No analysis data yet")
    
    print(f"\n{'='*60}\n")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python check_analysis_status.py <app_id>")
        print("\nExample:")
        print("  python check_analysis_status.py 6021586b-3404-428a-8eee-84de623a2a2c")
        sys.exit(1)
    
    check_status(sys.argv[1])
