"""
Security Audit Logger - Phase 6

Logs all security decisions and validations to Firestore for audit trail.
"""

from enum import Enum
from typing import Dict, Any, Optional, List
from datetime import datetime
from core.database.firebase import initialize_store


class SecurityDecision(str, Enum):
    """Security decision types."""
    APPROVED = "approved"
    DENIED = "denied"
    WARNING = "warning"
    OVERRIDE = "override"


class SecuritySeverity(str, Enum):
    """Security violation severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class SecurityAuditLogger:
    """Logs security decisions and validations for audit trail."""
    
    def __init__(self):
        """Initialize the audit logger."""
        self.db = initialize_store()
        self.collection = self.db.collection('security_audit_log')
    
    def log_iam_policy_validation(
        self,
        policy: Dict[str, Any],
        decision: SecurityDecision,
        reasoning: str,
        violations: Optional[List[str]] = None,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None
    ) -> str:
        """
        Log IAM policy validation.
        
        Args:
            policy: IAM policy document
            decision: Security decision (approved/denied)
            reasoning: Reason for decision
            violations: List of violations found
            user_id: User who triggered validation
            app_id: Application ID
            deployment_id: Deployment ID
            
        Returns:
            Audit log entry ID
        """
        severity = self._determine_severity(violations)
        
        entry = {
            'type': 'iam_policy_validation',
            'decision': decision.value,
            'severity': severity.value,
            'reasoning': reasoning,
            'violations': violations or [],
            'violation_count': len(violations) if violations else 0,
            'policy_name': policy.get('PolicyName', 'unnamed'),
            'policy': policy,
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def log_security_group_validation(
        self,
        security_group: Dict[str, Any],
        decision: SecurityDecision,
        reasoning: str,
        violations: Optional[List[str]] = None,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None
    ) -> str:
        """
        Log security group validation.
        
        Args:
            security_group: Security group configuration
            decision: Security decision
            reasoning: Reason for decision
            violations: List of violations found
            user_id: User who triggered validation
            app_id: Application ID
            deployment_id: Deployment ID
            
        Returns:
            Audit log entry ID
        """
        severity = self._determine_severity(violations)
        
        entry = {
            'type': 'security_group_validation',
            'decision': decision.value,
            'severity': severity.value,
            'reasoning': reasoning,
            'violations': violations or [],
            'violation_count': len(violations) if violations else 0,
            'security_group_name': security_group.get('GroupName', 'unnamed'),
            'security_group': security_group,
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def log_deployment_blocked(
        self,
        reasoning: str,
        violations: List[str],
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Log blocked deployment due to security violations.
        
        Args:
            reasoning: Reason for blocking
            violations: List of violations
            user_id: User who attempted deployment
            app_id: Application ID
            deployment_id: Deployment ID
            context: Additional context
            
        Returns:
            Audit log entry ID
        """
        severity = SecuritySeverity.CRITICAL
        
        entry = {
            'type': 'deployment_blocked',
            'decision': SecurityDecision.DENIED.value,
            'severity': severity.value,
            'reasoning': reasoning,
            'violations': violations,
            'violation_count': len(violations),
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'context': context or {},
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def log_deployment_approved(
        self,
        reasoning: str,
        security_score: int,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None,
        warnings: Optional[List[str]] = None
    ) -> str:
        """
        Log approved deployment.
        
        Args:
            reasoning: Reason for approval
            security_score: Security score (0-100)
            user_id: User who triggered deployment
            app_id: Application ID
            deployment_id: Deployment ID
            warnings: List of warnings (non-blocking)
            
        Returns:
            Audit log entry ID
        """
        entry = {
            'type': 'deployment_approved',
            'decision': SecurityDecision.APPROVED.value,
            'severity': SecuritySeverity.INFO.value,
            'reasoning': reasoning,
            'security_score': security_score,
            'warnings': warnings or [],
            'warning_count': len(warnings) if warnings else 0,
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def log_security_override(
        self,
        reasoning: str,
        violations: List[str],
        user_id: str,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None,
        override_reason: Optional[str] = None
    ) -> str:
        """
        Log security override (user bypassed warnings).
        
        Args:
            reasoning: Reason for override
            violations: List of violations that were overridden
            user_id: User who performed override
            app_id: Application ID
            deployment_id: Deployment ID
            override_reason: User-provided reason for override
            
        Returns:
            Audit log entry ID
        """
        severity = SecuritySeverity.HIGH
        
        entry = {
            'type': 'security_override',
            'decision': SecurityDecision.OVERRIDE.value,
            'severity': severity.value,
            'reasoning': reasoning,
            'violations': violations,
            'violation_count': len(violations),
            'override_reason': override_reason,
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def log_encryption_validation(
        self,
        resource_type: str,
        resource_name: str,
        encryption_enabled: bool,
        decision: SecurityDecision,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None
    ) -> str:
        """
        Log encryption validation for resources.
        
        Args:
            resource_type: Type of resource (S3, RDS, EBS)
            resource_name: Name of resource
            encryption_enabled: Whether encryption is enabled
            decision: Security decision
            user_id: User ID
            app_id: Application ID
            deployment_id: Deployment ID
            
        Returns:
            Audit log entry ID
        """
        severity = SecuritySeverity.CRITICAL if not encryption_enabled else SecuritySeverity.INFO
        
        entry = {
            'type': 'encryption_validation',
            'decision': decision.value,
            'severity': severity.value,
            'resource_type': resource_type,
            'resource_name': resource_name,
            'encryption_enabled': encryption_enabled,
            'reasoning': f"Encryption {'enabled' if encryption_enabled else 'disabled'} for {resource_type}",
            'user_id': user_id,
            'app_id': app_id,
            'deployment_id': deployment_id,
            'timestamp': datetime.utcnow().isoformat(),
            'created_at': datetime.utcnow()
        }
        
        doc_ref = self.collection.add(entry)
        return doc_ref[1].id
    
    def get_audit_log(
        self,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None,
        deployment_id: Optional[str] = None,
        decision: Optional[SecurityDecision] = None,
        severity: Optional[SecuritySeverity] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Query audit log with filters.
        
        Args:
            user_id: Filter by user ID
            app_id: Filter by application ID
            deployment_id: Filter by deployment ID
            decision: Filter by decision type
            severity: Filter by severity
            limit: Maximum number of entries to return
            
        Returns:
            List of audit log entries
        """
        query = self.collection
        
        if user_id:
            query = query.where('user_id', '==', user_id)
        if app_id:
            query = query.where('app_id', '==', app_id)
        if deployment_id:
            query = query.where('deployment_id', '==', deployment_id)
        if decision:
            query = query.where('decision', '==', decision.value)
        if severity:
            query = query.where('severity', '==', severity.value)
        
        query = query.order_by('created_at', direction='DESCENDING').limit(limit)
        
        entries = []
        for doc in query.stream():
            entry = doc.to_dict()
            entry['id'] = doc.id
            entries.append(entry)
        
        return entries
    
    def get_security_stats(
        self,
        user_id: Optional[str] = None,
        app_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get security statistics.
        
        Args:
            user_id: Filter by user ID
            app_id: Filter by application ID
            
        Returns:
            Statistics dict
        """
        query = self.collection
        
        if user_id:
            query = query.where('user_id', '==', user_id)
        if app_id:
            query = query.where('app_id', '==', app_id)
        
        entries = list(query.stream())
        
        stats = {
            'total_validations': len(entries),
            'approved': 0,
            'denied': 0,
            'warnings': 0,
            'overrides': 0,
            'critical_violations': 0,
            'high_violations': 0,
            'medium_violations': 0,
            'low_violations': 0,
            'by_type': {},
            'recent_violations': []
        }
        
        for doc in entries:
            entry = doc.to_dict()
            decision = entry.get('decision')
            severity = entry.get('severity')
            entry_type = entry.get('type')
            
            # Count by decision
            if decision == SecurityDecision.APPROVED.value:
                stats['approved'] += 1
            elif decision == SecurityDecision.DENIED.value:
                stats['denied'] += 1
            elif decision == SecurityDecision.WARNING.value:
                stats['warnings'] += 1
            elif decision == SecurityDecision.OVERRIDE.value:
                stats['overrides'] += 1
            
            # Count by severity
            if severity == SecuritySeverity.CRITICAL.value:
                stats['critical_violations'] += 1
            elif severity == SecuritySeverity.HIGH.value:
                stats['high_violations'] += 1
            elif severity == SecuritySeverity.MEDIUM.value:
                stats['medium_violations'] += 1
            elif severity == SecuritySeverity.LOW.value:
                stats['low_violations'] += 1
            
            # Count by type
            stats['by_type'][entry_type] = stats['by_type'].get(entry_type, 0) + 1
            
            # Collect recent violations
            if decision == SecurityDecision.DENIED.value and len(stats['recent_violations']) < 10:
                stats['recent_violations'].append({
                    'id': doc.id,
                    'type': entry_type,
                    'reasoning': entry.get('reasoning'),
                    'timestamp': entry.get('timestamp')
                })
        
        return stats
    
    def _determine_severity(self, violations: Optional[List[str]]) -> SecuritySeverity:
        """
        Determine severity based on violations.
        
        Args:
            violations: List of violation messages
            
        Returns:
            Severity level
        """
        if not violations:
            return SecuritySeverity.INFO
        
        # Check for critical keywords
        critical_keywords = ['ssh', 'rdp', 'port 22', 'port 3389', 'wildcard', '*']
        high_keywords = ['public', 'encryption', 'accessible']
        
        for violation in violations:
            violation_lower = violation.lower()
            if any(keyword in violation_lower for keyword in critical_keywords):
                return SecuritySeverity.CRITICAL
            if any(keyword in violation_lower for keyword in high_keywords):
                return SecuritySeverity.HIGH
        
        return SecuritySeverity.MEDIUM
