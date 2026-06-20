"""
Security API Routes - Phase 6

Endpoints for security validation and audit log.
"""

from fastapi import APIRouter, HTTPException, Query, status
from typing import Optional, List
from pydantic import BaseModel
from backend.security.security_audit_logger import (
    SecurityAuditLogger,
    SecurityDecision,
    SecuritySeverity
)
from agents.security_agent import SecurityAgent
from core.database.firebase import initialize_store


security_router = APIRouter()
audit_logger = SecurityAuditLogger()
security_agent = SecurityAgent(audit_logger=audit_logger)


class SecurityValidationRequest(BaseModel):
    """Request to validate deployment security."""
    deployment_spec: dict
    app_id: str
    user_id: str


class SecurityOverrideRequest(BaseModel):
    """Request to override security warnings."""
    deployment_id: str
    app_id: str
    user_id: str
    override_reason: str
    violations: List[str]


@security_router.post("/security/validate-deployment")
async def validate_deployment_security(request: SecurityValidationRequest):
    """
    Validate deployment for security violations.
    
    This runs before infrastructure provisioning to catch security issues.
    
    Args:
        request: Validation request with deployment spec
        
    Returns:
        Validation result with violations and decision
    """
    try:
        result = security_agent.validate_deployment_security(request.deployment_spec)
        
        # Log the validation
        if result['is_valid']:
            audit_logger.log_deployment_approved(
                reasoning="Deployment passed security validation",
                security_score=100,
                user_id=request.user_id,
                app_id=request.app_id
            )
        else:
            audit_logger.log_deployment_blocked(
                reasoning="Deployment has security violations",
                violations=result['violations'],
                user_id=request.user_id,
                app_id=request.app_id,
                context={'deployment_spec': request.deployment_spec}
            )
        
        return {
            'is_valid': result['is_valid'],
            'decision': result['decision'],
            'violations': result['violations'],
            'can_override': False,  # Critical violations cannot be overridden
            'message': 'Deployment approved' if result['is_valid'] else 'Deployment blocked due to security violations'
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Security validation failed: {str(e)}"
        )


@security_router.post("/security/override")
async def override_security_warnings(request: SecurityOverrideRequest):
    """
    Override security warnings (not critical violations).
    
    Allows user to proceed with deployment despite warnings.
    Logs the override for audit trail.
    
    Args:
        request: Override request with reason
        
    Returns:
        Override confirmation
    """
    try:
        # Log the override
        audit_logger.log_security_override(
            reasoning="User overrode security warnings",
            violations=request.violations,
            user_id=request.user_id,
            app_id=request.app_id,
            deployment_id=request.deployment_id,
            override_reason=request.override_reason
        )
        
        return {
            'success': True,
            'message': 'Security warnings overridden',
            'override_logged': True
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Override failed: {str(e)}"
        )


@security_router.get("/security/audit-log")
async def get_audit_log(
    user_id: Optional[str] = Query(None),
    app_id: Optional[str] = Query(None),
    deployment_id: Optional[str] = Query(None),
    decision: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    limit: int = Query(100, le=1000)
):
    """
    Get security audit log with filters.
    
    Args:
        user_id: Filter by user ID
        app_id: Filter by application ID
        deployment_id: Filter by deployment ID
        decision: Filter by decision (approved/denied/warning/override)
        severity: Filter by severity (critical/high/medium/low/info)
        limit: Maximum entries to return
        
    Returns:
        List of audit log entries
    """
    try:
        # Convert string enums to enum types
        decision_enum = SecurityDecision(decision) if decision else None
        severity_enum = SecuritySeverity(severity) if severity else None
        
        entries = audit_logger.get_audit_log(
            user_id=user_id,
            app_id=app_id,
            deployment_id=deployment_id,
            decision=decision_enum,
            severity=severity_enum,
            limit=limit
        )
        
        return {
            'entries': entries,
            'count': len(entries),
            'filters': {
                'user_id': user_id,
                'app_id': app_id,
                'deployment_id': deployment_id,
                'decision': decision,
                'severity': severity
            }
        }
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid filter value: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get audit log: {str(e)}"
        )


@security_router.get("/security/stats")
async def get_security_stats(
    user_id: Optional[str] = Query(None),
    app_id: Optional[str] = Query(None)
):
    """
    Get security statistics.
    
    Args:
        user_id: Filter by user ID
        app_id: Filter by application ID
        
    Returns:
        Security statistics
    """
    try:
        stats = audit_logger.get_security_stats(
            user_id=user_id,
            app_id=app_id
        )
        
        return stats
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get stats: {str(e)}"
        )


@security_router.get("/security/audit-log/export")
async def export_audit_log(
    user_id: Optional[str] = Query(None),
    app_id: Optional[str] = Query(None),
    format: str = Query("json", regex="^(json|csv)$")
):
    """
    Export audit log as JSON or CSV.
    
    Args:
        user_id: Filter by user ID
        app_id: Filter by application ID
        format: Export format (json or csv)
        
    Returns:
        Audit log in requested format
    """
    try:
        entries = audit_logger.get_audit_log(
            user_id=user_id,
            app_id=app_id,
            limit=10000  # Large limit for export
        )
        
        if format == "csv":
            # Convert to CSV format
            import csv
            import io
            
            output = io.StringIO()
            if entries:
                fieldnames = ['id', 'type', 'decision', 'severity', 'reasoning', 
                             'violation_count', 'timestamp', 'user_id', 'app_id']
                writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(entries)
            
            return {
                'format': 'csv',
                'data': output.getvalue(),
                'count': len(entries)
            }
        else:
            # Return as JSON
            return {
                'format': 'json',
                'data': entries,
                'count': len(entries)
            }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Export failed: {str(e)}"
        )


@security_router.get("/applications/{app_id}/security-score")
async def get_application_security_score(app_id: str):
    """
    Get security score for an application.
    
    Args:
        app_id: Application ID
        
    Returns:
        Security score and recent violations
    """
    try:
        stats = audit_logger.get_security_stats(app_id=app_id)
        
        # Calculate overall security score
        total = stats['total_validations']
        if total == 0:
            score = 100
        else:
            # Score based on approval rate and violation severity
            approval_rate = stats['approved'] / total
            violation_penalty = (
                stats['critical_violations'] * 20 +
                stats['high_violations'] * 10 +
                stats['medium_violations'] * 5 +
                stats['low_violations'] * 2
            )
            score = max(0, int(approval_rate * 100 - violation_penalty))
        
        return {
            'app_id': app_id,
            'security_score': score,
            'total_validations': total,
            'approved': stats['approved'],
            'denied': stats['denied'],
            'warnings': stats['warnings'],
            'overrides': stats['overrides'],
            'recent_violations': stats['recent_violations']
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get security score: {str(e)}"
        )
