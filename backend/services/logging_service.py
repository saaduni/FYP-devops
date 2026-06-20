"""Logging Service for comprehensive audit and debugging.

This service provides centralized logging to Firebase Firestore with support for:
- User command logging
- Agent decision logging with reasoning
- AWS API call logging (credentials redacted)
- Error logging with stack traces and context
- S3 archival for logs older than 90 days
"""

import traceback
from datetime import datetime, timedelta
from typing import Any, Dict, Optional
from uuid import uuid4

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    FIREBASE_AVAILABLE = True
except ImportError:
    FIREBASE_AVAILABLE = False
    print("Warning: firebase-admin not installed. Logging will use fallback mode.")

from core.models import AgentType
from security.credential_sanitizer import CredentialSanitizer


class LoggingService:
    """Centralized logging to Firebase with S3 archival."""
    
    def __init__(
        self,
        firebase_credentials_path: Optional[str] = None,
        collection_name: str = "logs"
    ):
        """
        Initialize logging service with Firebase.
        
        Args:
            firebase_credentials_path: Path to Firebase service account JSON
            collection_name: Firestore collection name for logs
        """
        self.collection_name = collection_name
        self.sanitizer = CredentialSanitizer()
        self.db = None
        
        if FIREBASE_AVAILABLE and firebase_credentials_path:
            try:
                # Initialize Firebase if not already initialized
                if not firebase_admin._apps:
                    cred = credentials.Certificate(firebase_credentials_path)
                    firebase_admin.initialize_app(cred)
                
                self.db = firestore.client()
            except Exception as e:
                print(f"Warning: Failed to initialize Firebase: {e}")
                self.db = None
        else:
            print("Warning: Firebase not configured. Logs will be printed to console.")
    
    async def log_command(
        self,
        user_id: str,
        command: str,
        timestamp: Optional[datetime] = None
    ) -> None:
        """
        Log user command to Firebase.
        
        Args:
            user_id: ID of the user who issued the command
            command: The natural language command
            timestamp: When the command was issued (defaults to now)
        """
        if timestamp is None:
            timestamp = datetime.utcnow()
        
        log_entry = {
            "log_id": str(uuid4()),
            "log_type": "command",
            "user_id": user_id,
            "command": command,
            "timestamp": timestamp,
            "created_at": datetime.utcnow()
        }
        
        await self._write_log(log_entry)
    
    async def log_agent_decision(
        self,
        agent: AgentType,
        decision: str,
        reasoning: str,
        context: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Log agent decision with reasoning for transparency.
        
        Args:
            agent: Type of agent making the decision
            decision: The decision made by the agent
            reasoning: Explanation of why the decision was made
            context: Additional context information
        """
        # Sanitize context to remove any credentials
        sanitized_context = self.sanitizer.sanitize_dict(context) if context else {}
        
        log_entry = {
            "log_id": str(uuid4()),
            "log_type": "agent_decision",
            "agent_type": agent.value,
            "decision": decision,
            "reasoning": reasoning,
            "context": sanitized_context,
            "timestamp": datetime.utcnow(),
            "created_at": datetime.utcnow()
        }
        
        await self._write_log(log_entry)
    
    async def log_aws_call(
        self,
        service: str,
        operation: str,
        parameters: Dict[str, Any],
        result: Any,
        duration_ms: Optional[float] = None
    ) -> None:
        """
        Log AWS API call (credentials redacted).
        
        Note: AWS credentials are NEVER included in logs.
        
        Args:
            service: AWS service name (e.g., "ec2", "rds", "s3")
            operation: API operation name (e.g., "RunInstances", "CreateBucket")
            parameters: API call parameters (credentials will be redacted)
            result: API call result (credentials will be redacted)
            duration_ms: Duration of the API call in milliseconds
        """
        # Sanitize parameters and result to remove credentials
        sanitized_params = self.sanitizer.sanitize_dict(parameters)
        sanitized_result = self.sanitizer.sanitize(result)
        
        log_entry = {
            "log_id": str(uuid4()),
            "log_type": "aws_call",
            "service": service,
            "operation": operation,
            "parameters": sanitized_params,
            "result": sanitized_result,
            "duration_ms": duration_ms,
            "timestamp": datetime.utcnow(),
            "created_at": datetime.utcnow()
        }
        
        await self._write_log(log_entry)
    
    async def log_error(
        self,
        error: Exception,
        context: Dict[str, Any],
        user_id: Optional[str] = None
    ) -> None:
        """
        Log error with stack trace and context.
        
        Args:
            error: The exception that occurred
            context: Contextual information about when/where the error occurred
            user_id: Optional user ID if error is user-specific
        """
        # Sanitize context to remove credentials
        sanitized_context = self.sanitizer.sanitize_dict(context)
        
        # Get stack trace
        stack_trace = traceback.format_exc()
        
        log_entry = {
            "log_id": str(uuid4()),
            "log_type": "error",
            "error_type": type(error).__name__,
            "error_message": str(error),
            "stack_trace": stack_trace,
            "context": sanitized_context,
            "user_id": user_id,
            "timestamp": datetime.utcnow(),
            "created_at": datetime.utcnow()
        }
        
        await self._write_log(log_entry)
    
    async def _write_log(self, log_entry: Dict[str, Any]) -> None:
        """
        Write log entry to Firebase or fallback to console.
        
        Args:
            log_entry: Log entry dictionary to write
        """
        if self.db:
            try:
                # Write to Firestore
                self.db.collection(self.collection_name).document(log_entry["log_id"]).set(log_entry)
            except Exception as e:
                # Fallback to console if Firebase write fails
                print(f"Failed to write log to Firebase: {e}")
                print(f"Log entry: {log_entry}")
        else:
            # Fallback to console logging
            print(f"[{log_entry['log_type'].upper()}] {log_entry}")
    
    async def query_logs(
        self,
        log_type: Optional[str] = None,
        user_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 100
    ) -> list:
        """
        Query logs from Firebase.
        
        Args:
            log_type: Filter by log type (command, agent_decision, aws_call, error)
            user_id: Filter by user ID
            start_time: Filter logs after this time
            end_time: Filter logs before this time
            limit: Maximum number of logs to return
            
        Returns:
            List of log entries matching the query
        """
        if not self.db:
            return []
        
        try:
            query = self.db.collection(self.collection_name)
            
            if log_type:
                query = query.where("log_type", "==", log_type)
            
            if user_id:
                query = query.where("user_id", "==", user_id)
            
            if start_time:
                query = query.where("timestamp", ">=", start_time)
            
            if end_time:
                query = query.where("timestamp", "<=", end_time)
            
            query = query.order_by("timestamp", direction=firestore.Query.DESCENDING)
            query = query.limit(limit)
            
            docs = query.stream()
            return [doc.to_dict() for doc in docs]
        
        except Exception as e:
            print(f"Failed to query logs: {e}")
            return []
    
    async def archive_old_logs(
        self,
        retention_days: int = 90,
        s3_bucket: Optional[str] = None
    ) -> int:
        """
        Archive logs older than retention period to S3.
        
        This method should be called periodically (e.g., daily) by a cleanup worker.
        
        Args:
            retention_days: Number of days to retain logs in Firestore
            s3_bucket: S3 bucket name for archival (if None, logs are just deleted)
            
        Returns:
            Number of logs archived/deleted
        """
        if not self.db:
            return 0
        
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            
            # Query old logs
            query = self.db.collection(self.collection_name)
            query = query.where("timestamp", "<", cutoff_date)
            
            old_logs = query.stream()
            archived_count = 0
            
            for log_doc in old_logs:
                log_data = log_doc.to_dict()
                
                # TODO: If s3_bucket is provided, upload to S3 before deleting
                # For now, just delete from Firestore
                
                # Delete from Firestore
                log_doc.reference.delete()
                archived_count += 1
            
            return archived_count
        
        except Exception as e:
            print(f"Failed to archive old logs: {e}")
            return 0
