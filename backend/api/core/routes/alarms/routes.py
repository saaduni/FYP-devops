"""API routes for CloudWatch alarm notifications."""

import logging
import sys
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request
from typing import Dict, Any, List

# Add backend directory to path for imports
backend_path = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

try:
    from api.core.dependencies import get_current_user
except ImportError:
    # Fallback for when dependencies module doesn't exist
    def get_current_user():
        return {"user_id": "test_user"}

from services.cloudwatch_alarm_handler import CloudWatchAlarmHandler
from services.notification_service import NotificationService, NotificationChannel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alarms", tags=["alarms"])


@router.post("/webhook")
async def receive_alarm_webhook(
    request: Request,
    alarm_handler: CloudWatchAlarmHandler = Depends()
):
    """
    Receive CloudWatch alarm notifications via webhook.
    
    This endpoint can be configured as an SNS subscription endpoint
    or EventBridge target to receive alarm notifications.
    
    Requirement: 11.4 - Send notifications when alarms trigger
    """
    try:
        # Parse request body
        body = await request.json()
        
        # Handle SNS subscription confirmation
        if body.get("Type") == "SubscriptionConfirmation":
            logger.info("Received SNS subscription confirmation")
            return {
                "status": "subscription_confirmed",
                "message": "Please confirm subscription via AWS Console"
            }
        
        # Handle SNS notification
        if body.get("Type") == "Notification":
            # Extract user_id from SNS message attributes or topic
            # In production, this would be extracted from the SNS topic or message attributes
            user_id = body.get("MessageAttributes", {}).get("user_id", {}).get("Value", "unknown")
            
            # Process alarm event
            await alarm_handler.handle_alarm_event(
                alarm_event=body,
                user_id=user_id,
                notification_channels=[NotificationChannel.WEBSOCKET]
            )
            
            return {"status": "processed", "message": "Alarm notification processed"}
        
        # Handle direct alarm event (for testing)
        if "alarm_name" in body:
            user_id = body.get("user_id", "unknown")
            
            await alarm_handler.handle_alarm_event(
                alarm_event=body,
                user_id=user_id,
                notification_channels=[NotificationChannel.WEBSOCKET]
            )
            
            return {"status": "processed", "message": "Alarm notification processed"}
        
        logger.warning(f"Received unknown alarm event format: {body.get('Type', 'unknown')}")
        return {"status": "ignored", "message": "Unknown event format"}
        
    except Exception as e:
        logger.error(f"Error processing alarm webhook: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to process alarm notification")


@router.post("/configure")
async def configure_alarm_notifications(
    alarm_arns: List[str],
    notification_channels: List[str],
    current_user: Dict[str, Any] = Depends(get_current_user),
    alarm_handler: CloudWatchAlarmHandler = Depends()
):
    """
    Configure notification channels for CloudWatch alarms.
    
    Requirement: 11.4 - Support configurable notification channels
    """
    try:
        # Convert channel strings to enum
        channels = []
        for channel_str in notification_channels:
            try:
                channels.append(NotificationChannel(channel_str))
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid notification channel: {channel_str}"
                )
        
        # Configure notifications
        result = await alarm_handler.configure_alarm_notifications(
            alarm_arns=alarm_arns,
            notification_channels=channels,
            user_id=current_user["user_id"]
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error configuring alarm notifications: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to configure alarm notifications"
        )


@router.post("/test")
async def test_alarm_notification(
    alarm_name: str,
    notification_channels: List[str],
    current_user: Dict[str, Any] = Depends(get_current_user),
    alarm_handler: CloudWatchAlarmHandler = Depends()
):
    """
    Send a test alarm notification.
    
    Useful for testing notification configuration.
    """
    try:
        # Convert channel strings to enum
        channels = []
        for channel_str in notification_channels:
            try:
                channels.append(NotificationChannel(channel_str))
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid notification channel: {channel_str}"
                )
        
        # Send test notification
        await alarm_handler.test_alarm_notification(
            alarm_name=alarm_name,
            user_id=current_user["user_id"],
            notification_channels=channels
        )
        
        return {
            "status": "sent",
            "message": f"Test notification sent for alarm: {alarm_name}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending test alarm notification: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to send test alarm notification"
        )


@router.get("/channels")
async def get_available_channels():
    """
    Get list of available notification channels.
    """
    return {
        "channels": [
            {
                "value": channel.value,
                "name": channel.name,
                "description": f"Send notifications via {channel.value}"
            }
            for channel in NotificationChannel
        ]
    }
