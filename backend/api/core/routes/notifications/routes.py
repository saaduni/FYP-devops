"""Notification API routes for testing notification service."""

from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from enum import Enum

import sys
from pathlib import Path

# Add backend directory to path for imports
backend_path = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

from services.notification_service import (
    NotificationService,
    NotificationChannel,
    NotificationType
)

try:
    from api.core.dependencies import get_current_user
except ImportError:
    # Fallback for when dependencies module doesn't exist
    def get_current_user():
        return {"user_id": "test_user"}

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationChannelEnum(str, Enum):
    """Notification channel enum for API."""
    WEBSOCKET = "websocket"
    EMAIL = "email"
    SLACK = "slack"
    SMS = "sms"


class DeploymentFailureRequest(BaseModel):
    """Request model for deployment failure notification."""
    deployment_id: str
    user_id: str
    error_details: Dict[str, Any]
    channels: Optional[List[str]] = None


class RollbackSuccessRequest(BaseModel):
    """Request model for rollback success notification."""
    deployment_id: str
    user_id: str
    rollback_details: Dict[str, Any]
    channels: Optional[List[str]] = None


class RollbackFailureRequest(BaseModel):
    """Request model for rollback failure notification."""
    deployment_id: str
    user_id: str
    failure_details: Dict[str, Any]
    channels: Optional[List[str]] = None


class CloudWatchAlarmRequest(BaseModel):
    """Request model for CloudWatch alarm notification."""
    alarm_name: str
    user_id: str
    alarm_details: Dict[str, Any]
    channels: Optional[List[str]] = None


# Initialize notification service (in production, this would be dependency injected)
notification_service = NotificationService()


def parse_channels(channel_names: Optional[List[str]]) -> List[NotificationChannel]:
    """Parse channel names to NotificationChannel enums."""
    if not channel_names:
        return [NotificationChannel.WEBSOCKET]
    
    channels = []
    for name in channel_names:
        try:
            channels.append(NotificationChannel(name.lower()))
        except ValueError:
            # Skip invalid channel names
            pass
    
    return channels if channels else [NotificationChannel.WEBSOCKET]


@router.post("/deployment-failure")
async def notify_deployment_failure(
    request: DeploymentFailureRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Send deployment failure notification.
    
    Args:
        request: Deployment failure notification request
        current_user: Current authenticated user
        
    Returns:
        Success response with remediation suggestions
    """
    try:
        channels = parse_channels(request.channels)
        
        await notification_service.notify_deployment_failure(
            deployment_id=request.deployment_id,
            user_id=request.user_id,
            error_details=request.error_details,
            channels=channels
        )
        
        # Generate remediation suggestions for response
        remediation_suggestions = notification_service._generate_remediation_suggestions(
            request.error_details
        )
        
        return {
            "success": True,
            "message": "Deployment failure notification sent",
            "deployment_id": request.deployment_id,
            "channels_used": [c.value for c in channels],
            "remediation_suggestions": remediation_suggestions
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rollback-success")
async def notify_rollback_success(
    request: RollbackSuccessRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Send rollback success notification.
    
    Args:
        request: Rollback success notification request
        current_user: Current authenticated user
        
    Returns:
        Success response with rollback details
    """
    try:
        channels = parse_channels(request.channels)
        
        await notification_service.notify_rollback_success(
            deployment_id=request.deployment_id,
            user_id=request.user_id,
            rollback_details=request.rollback_details,
            channels=channels
        )
        
        return {
            "success": True,
            "message": "Rollback success notification sent",
            "deployment_id": request.deployment_id,
            "channels_used": [c.value for c in channels],
            "rollback_details": request.rollback_details
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rollback-failure")
async def notify_rollback_failure(
    request: RollbackFailureRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Send rollback failure notification (critical).
    
    Args:
        request: Rollback failure notification request
        current_user: Current authenticated user
        
    Returns:
        Success response with manual cleanup instructions
    """
    try:
        channels = parse_channels(request.channels)
        
        await notification_service.notify_rollback_failure(
            deployment_id=request.deployment_id,
            user_id=request.user_id,
            failure_details=request.failure_details,
            channels=channels
        )
        
        # Generate cleanup instructions for response
        cleanup_instructions = notification_service._generate_cleanup_instructions(
            request.failure_details
        )
        
        return {
            "success": True,
            "message": "Rollback failure notification sent",
            "deployment_id": request.deployment_id,
            "channels_used": [c.value for c in channels],
            "severity": "critical",
            "manual_cleanup_instructions": cleanup_instructions
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/cloudwatch-alarm")
async def notify_cloudwatch_alarm(
    request: CloudWatchAlarmRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Send CloudWatch alarm notification.
    
    Args:
        request: CloudWatch alarm notification request
        current_user: Current authenticated user
        
    Returns:
        Success response with alarm details
    """
    try:
        channels = parse_channels(request.channels)
        
        await notification_service.notify_cloudwatch_alarm(
            alarm_name=request.alarm_name,
            alarm_details=request.alarm_details,
            user_id=request.user_id,
            channels=channels
        )
        
        return {
            "success": True,
            "message": "CloudWatch alarm notification sent",
            "alarm_name": request.alarm_name,
            "channels_used": [c.value for c in channels],
            "alarm_details": request.alarm_details
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
