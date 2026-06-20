#!/usr/bin/env python3
"""
Update IAM policy for opsynth-backend user to include CodeBuild permissions.
"""
import boto3
import json
import os

def update_iam_policy():
    """Update the IAM policy to include CodeBuild permissions."""
    
    # Read the policy file
    policy_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'aws',
        'aws-policies',
        'opsynth-backend-policy.json'
    )
    
    with open(policy_path, 'r') as f:
        policy_document = json.load(f)
    
    print("Policy to apply:")
    print(json.dumps(policy_document, indent=2))
    
    # Get the IAM client
    iam = boto3.client('iam')
    
    # Policy name
    policy_name = 'OpSynthBackendPolicy'
    user_name = 'opsynth-backend'
    
    try:
        # List user policies to find the policy
        response = iam.list_user_policies(UserName=user_name)
        
        if policy_name in response['PolicyNames']:
            # Update existing inline policy
            iam.put_user_policy(
                UserName=user_name,
                PolicyName=policy_name,
                PolicyDocument=json.dumps(policy_document)
            )
            print(f"✓ Updated inline policy '{policy_name}' for user '{user_name}'")
        else:
            # Create new inline policy
            iam.put_user_policy(
                UserName=user_name,
                PolicyName=policy_name,
                PolicyDocument=json.dumps(policy_document)
            )
            print(f"✓ Created inline policy '{policy_name}' for user '{user_name}'")
            
        print("\n✓ IAM policy updated successfully!")
        print("The opsynth-backend user now has CodeBuild permissions.")
        
    except Exception as e:
        print(f"✗ Error updating IAM policy: {e}")
        print("\nManual steps:")
        print("1. Go to AWS IAM Console")
        print("2. Find user 'opsynth-backend'")
        print("3. Add inline policy with the content from:")
        print(f"   {policy_path}")
        return 1
    
    return 0

if __name__ == '__main__':
    exit(update_iam_policy())
