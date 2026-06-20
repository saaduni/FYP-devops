"""
Audit Logger for Environment Variable Changes
Logs all changes to CloudWatch and Firestore for compliance
"""

import boto3
from datetime import datetime
from typing import Dict, List
from core.database.firebase import initialize_store


class AuditLogger:
    """Logs security-sensitive operations"""
    
    def __init__(self, session: boto3.Session = None):
        if session:
            self.cloudwatch = session.client('logs')
        else:
            self.cloudwatch = boto3.client('logs')
        
        self.log_group = '/opsynth/audit/env-vars'
        self._ensure_log_group_exists()
    
    def _ensure_log_group_exists(self):
        """Create log group if it doesn't exist"""
        try:
            self.cloudwatch.create_log_group(logGroupName=self.log_group)
            self.cloudwatch.put_retention_policy(
                logGroupName=self.log_group,
                retentionInDays=90  # Keep audit logs for 90 days
            )
        except self.cloudwatch.exceptions.ResourceAlreadyExistsException:
            pass
        except Exception as e:
            # Log error but don't fail - audit logging is important but not critical
            print(f"Warning: Could not create CloudWatch log group: {str(e)}")
    
    async def log_env_var_change(
        self,
        app_id: str,
        user_id: str,
        action: str,  # 'create', 'update', 'delete'
        changes: Dict
    ):
        """
        Log environment variable changes
        
        Args:
            app_id: Application ID
            user_id: User who made the change
            action: Type of action
            changes: Details of what changed
        """
        timestamp = datetime.utcnow()
        
        # Log to CloudWatch
        log_stream = f"{app_id}/{timestamp.strftime('%Y/%m/%d')}"
        
        try:
            self.cloudwatch.create_log_stream(
                logGroupName=self.log_group,
                logStreamName=log_stream
            )
        except self.cloudwatch.exceptions.ResourceAlreadyExistsException:
            pass
        except Exception as e:
            print(f"Warning: Could not create CloudWatch log stream: {str(e)}")
        
        log_entry = {
            'timestamp': timestamp.isoformat(),
            'app_id': app_id,
            'user_id': user_id,
            'action': action,
            'changes': changes,
            'ip_address': changes.get('ip_address', 'unknown')
        }
        
        try:
            self.cloudwatch.put_log_events(
                logGroupName=self.log_group,
                logStreamName=log_stream,
                logEvents=[{
                    'timestamp': int(timestamp.timestamp() * 1000),
                    'message': str(log_entry)
                }]
            )
        except Exception as e:
            print(f"Warning: Could not write to CloudWatch: {str(e)}")
        
        # Also log to Firestore for easy querying
        try:
            db = initialize_store()
            db.collection("audit_logs").add({
                **log_entry,
                'created_at': timestamp
            })
        except Exception as e:
            print(f"Warning: Could not write to Firestore audit log: {str(e)}")
