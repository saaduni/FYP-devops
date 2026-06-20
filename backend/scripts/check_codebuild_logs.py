"""
Get detailed CodeBuild logs to see the actual error.
"""

import boto3
import sys
import os

def get_logs(build_id):
    """Get detailed logs from CodeBuild."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    codebuild = boto3.client('codebuild', region_name=region)
    logs = boto3.client('logs', region_name=region)
    
    try:
        # Get build details
        response = codebuild.batch_get_builds(ids=[build_id])
        
        if not response['builds']:
            print(f"✗ Build not found: {build_id}")
            return False
        
        build = response['builds'][0]
        
        print(f"Build ID: {build_id}")
        print(f"Status: {build['buildStatus']}")
        print(f"\nEnvironment Variables:")
        for env_var in build.get('environment', {}).get('environmentVariables', []):
            print(f"  {env_var['name']} = {env_var['value']}")
        
        # Get CloudWatch logs
        log_info = build.get('logs', {})
        log_group = log_info.get('groupName')
        log_stream = log_info.get('streamName')
        
        if log_group and log_stream:
            print(f"\n{'='*60}")
            print(f"CloudWatch Logs:")
            print(f"{'='*60}\n")
            
            try:
                response = logs.get_log_events(
                    logGroupName=log_group,
                    logStreamName=log_stream,
                    startFromHead=True
                )
                
                for event in response['events']:
                    print(event['message'])
                    
            except Exception as e:
                print(f"✗ Could not fetch logs: {e}")
        else:
            print("\n⚠ No CloudWatch logs available yet")
        
        # Print phases
        print(f"\n{'='*60}")
        print(f"Build Phases:")
        print(f"{'='*60}\n")
        
        for phase in build.get('phases', []):
            phase_type = phase.get('phaseType')
            phase_status = phase.get('phaseStatus')
            print(f"\n{phase_type}: {phase_status}")
            
            if phase.get('contexts'):
                for ctx in phase['contexts']:
                    print(f"  {ctx.get('message', '')}")
        
        return True
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python check_codebuild_logs.py <build-id>")
        print("\nExample:")
        print("  python check_codebuild_logs.py opsynth-repo-analyzer:abc123...")
        sys.exit(1)
    
    get_logs(sys.argv[1])
