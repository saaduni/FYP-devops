"""
Fetch analysis results from Firestore for debugging.
"""

import sys
import json
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

def fetch_analysis(app_id):
    """Fetch analysis results from Firestore."""
    
    from core.database.firebase import initialize_store
    
    db = initialize_store()
    app_doc = db.collection('applications').document(app_id).get()
    
    if not app_doc.exists:
        print(f"✗ Application not found: {app_id}")
        return False
    
    app_data = app_doc.to_dict()
    
    print("=" * 60)
    print(f"Application: {app_data.get('name')}")
    print("=" * 60)
    
    print(f"\nAnalysis Status: {app_data.get('analysis_status')}")
    print(f"Analysis Version: {app_data.get('codeAnalysisVersion')}")
    
    if app_data.get('analysis_started_at'):
        print(f"Started: {app_data.get('analysis_started_at')}")
    if app_data.get('analysis_completed_at'):
        print(f"Completed: {app_data.get('analysis_completed_at')}")
    
    analysis = app_data.get('codeAnalysis')
    
    if not analysis:
        print("\n✗ No analysis data found")
        return False
    
    print("\n" + "=" * 60)
    print("Analysis Results:")
    print("=" * 60)
    print(json.dumps(analysis, indent=2))
    
    return True

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python fetch_analysis_result.py <app-id>")
        sys.exit(1)
    
    fetch_analysis(sys.argv[1])
