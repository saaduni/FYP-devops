#!/usr/bin/env python3
"""
Check CodeBuild status for a build.
"""
import boto3
import sys

def check_build(build_id: str):
    """Check CodeBuild build status."""
    codebuild = boto3.client('codebuild', region_name='us-east-1')
    
    try:
        response = codebuild.batch_get_builds(ids=[build_id])
        
        if not response['builds']:
            print(f"❌ Build {build_id} not found")
            return
        
        build = response['builds'][0]
        
        print(f"\n{'='*60}")
        print(f"Build ID: {build_id}")
        print(f"{'='*60}\n")
        
        print(f"Status: {build['buildStatus']}")
        print(f"Phase: {build.get('currentPhase', 'N/A')}")
        print(f"Started: {build.get('startTime', 'N/A')}")
        print(f"Ended: {build.get('endTime', 'N/A')}")
        
        if build.get('phases'):
            print(f"\nPhases:")
            for phase in build['phases']:
                status = phase.get('phaseStatus', 'UNKNOWN')
                phase_type = phase.get('phaseType', 'UNKNOWN')
                duration = phase.get('durationInSeconds', 0)
                print(f"  {phase_type}: {status} ({duration}s)")
                
                if phase.get('contexts'):
                    for ctx in phase['contexts']:
                        if ctx.get('message'):
                            print(f"    → {ctx['message']}")
        
        # Get logs
        if build.get('logs', {}).get('deepLink'):
            print(f"\n📋 Logs: {build['logs']['deepLink']}")
        
        print(f"\n{'='*60}\n")
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python check_codebuild_status.py <build_id>")
        print("\nExample:")
        print("  python check_codebuild_status.py opsynth-repo-analyzer:a48b9cf1-c077-4a3b-8936-8f1ff583e2e5")
        sys.exit(1)
    
    check_build(sys.argv[1])
