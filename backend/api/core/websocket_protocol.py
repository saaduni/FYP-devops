"""
WebSocket message protocol schemas using Pydantic models.

Defines standardized message formats for WebSocket communication.
"""
from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, validator
from datetime import datetime
from enum import Enum


class MessageType(str, Enum):
    """WebSocket message types."""
    CONNECTION = "connection"
    STATUS_UPDATE = "status_update"
    ERROR = "error"
    COMPLETION = "completion"
    PING = "ping"
    PONG = "pong"
    WARNING = "warning"
    SUBSCRIPTION = "subscription"


class DeploymentStatus(str, Enum):
    """Deployment status values."""
    PENDING = "pending"
    INITIALIZING = "initializing"
    IN_PROGRESS = "in_progress"
    DEPLOYING = "deploying"
    VALIDATING = "validating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BaseMessage(BaseModel):
    """Base message schema with common fields."""
    type: MessageType = Field(..., description="Message type")
    timestamp: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat(),
        description="ISO 8601 timestamp"
    )
    
    class Config:
        use_enum_values = True


class ConnectionMessage(BaseMessage):
    """Connection confirmation message."""
    type: Literal[MessageType.CONNECTION] = MessageType.CONNECTION
    message: str = Field(..., description="Connection confirmation message")
    deployment_id: str = Field(..., description="Deployment ID subscribed to")


class StatusUpdateMessage(BaseMessage):
    """Deployment status update message."""
    type: Literal[MessageType.STATUS_UPDATE] = MessageType.STATUS_UPDATE
    deployment_id: str = Field(..., description="Deployment ID")
    status: DeploymentStatus = Field(..., description="Current deployment status")
    progress: int = Field(..., ge=0, le=100, description="Progress percentage (0-100)")
    current_step: str = Field(default="", description="Description of current step")
    additional_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional deployment data"
    )
    
    @validator('progress')
    def validate_progress(cls, v):
        """Validate progress is between 0 and 100."""
        if not 0 <= v <= 100:
            raise ValueError("Progress must be between 0 and 100")
        return v


class ErrorMessage(BaseMessage):
    """Error message schema."""
    type: Literal[MessageType.ERROR] = MessageType.ERROR
    deployment_id: str = Field(..., description="Deployment ID")
    error_code: str = Field(..., description="Error code")
    error_message: str = Field(..., description="Human-readable error message")
    details: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional error details"
    )


class CompletionMessage(BaseMessage):
    """Deployment completion message."""
    type: Literal[MessageType.COMPLETION] = MessageType.COMPLETION
    deployment_id: str = Field(..., description="Deployment ID")
    success: bool = Field(..., description="Whether deployment succeeded")
    message: str = Field(..., description="Completion message")
    result: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Deployment result data"
    )


class PingMessage(BaseModel):
    """Ping message for keepalive."""
    type: Literal[MessageType.PING] = MessageType.PING


class PongMessage(BaseMessage):
    """Pong response message."""
    type: Literal[MessageType.PONG] = MessageType.PONG


class WarningMessage(BaseMessage):
    """Warning message (e.g., rate limiting)."""
    type: Literal[MessageType.WARNING] = MessageType.WARNING
    message: str = Field(..., description="Warning message")


class SubscriptionRequest(BaseModel):
    """Subscription request from client."""
    type: Literal[MessageType.SUBSCRIPTION] = MessageType.SUBSCRIPTION
    action: Literal["subscribe", "unsubscribe"] = Field(..., description="Subscription action")
    deployment_id: str = Field(..., description="Deployment ID to subscribe/unsubscribe")


class SubscriptionResponse(BaseMessage):
    """Subscription response to client."""
    type: Literal[MessageType.SUBSCRIPTION] = MessageType.SUBSCRIPTION
    success: bool = Field(..., description="Whether subscription succeeded")
    deployment_id: str = Field(..., description="Deployment ID")
    message: str = Field(..., description="Response message")


# Union type for all outgoing messages (server to client)
OutgoingMessage = (
    ConnectionMessage |
    StatusUpdateMessage |
    ErrorMessage |
    CompletionMessage |
    PongMessage |
    WarningMessage |
    SubscriptionResponse
)

# Union type for all incoming messages (client to server)
IncomingMessage = (
    PingMessage |
    SubscriptionRequest
)


def create_connection_message(deployment_id: str, message: str = "Connected to deployment updates") -> Dict[str, Any]:
    """
    Create a connection confirmation message.
    
    Args:
        deployment_id: Deployment ID
        message: Connection message
        
    Returns:
        Message dictionary
    """
    msg = ConnectionMessage(
        deployment_id=deployment_id,
        message=message
    )
    return msg.model_dump()


def create_status_update_message(
    deployment_id: str,
    status: str,
    progress: int,
    current_step: str = "",
    additional_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a status update message.
    
    Args:
        deployment_id: Deployment ID
        status: Deployment status
        progress: Progress percentage (0-100)
        current_step: Current step description
        additional_data: Additional data
        
    Returns:
        Message dictionary
    """
    msg = StatusUpdateMessage(
        deployment_id=deployment_id,
        status=status,
        progress=progress,
        current_step=current_step,
        additional_data=additional_data
    )
    return msg.model_dump()


def create_error_message(
    deployment_id: str,
    error_code: str,
    error_message: str,
    details: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create an error message.
    
    Args:
        deployment_id: Deployment ID
        error_code: Error code
        error_message: Error message
        details: Additional error details
        
    Returns:
        Message dictionary
    """
    msg = ErrorMessage(
        deployment_id=deployment_id,
        error_code=error_code,
        error_message=error_message,
        details=details
    )
    return msg.model_dump()


def create_completion_message(
    deployment_id: str,
    success: bool,
    message: str,
    result: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a completion message.
    
    Args:
        deployment_id: Deployment ID
        success: Whether deployment succeeded
        message: Completion message
        result: Result data
        
    Returns:
        Message dictionary
    """
    msg = CompletionMessage(
        deployment_id=deployment_id,
        success=success,
        message=message,
        result=result
    )
    return msg.model_dump()


def create_pong_message() -> Dict[str, Any]:
    """
    Create a pong response message.
    
    Returns:
        Message dictionary
    """
    msg = PongMessage()
    return msg.model_dump()


def create_warning_message(message: str) -> Dict[str, Any]:
    """
    Create a warning message.
    
    Args:
        message: Warning message
        
    Returns:
        Message dictionary
    """
    msg = WarningMessage(message=message)
    return msg.model_dump()


def validate_incoming_message(data: Dict[str, Any]) -> bool:
    """
    Validate an incoming message from client.
    
    Args:
        data: Message data dictionary
        
    Returns:
        True if valid, False otherwise
    """
    try:
        message_type = data.get("type")
        
        if message_type == MessageType.PING:
            PingMessage(**data)
            return True
        elif message_type == MessageType.SUBSCRIPTION:
            SubscriptionRequest(**data)
            return True
        else:
            # Unknown message type
            return False
            
    except Exception:
        return False


def validate_outgoing_message(data: Dict[str, Any]) -> bool:
    """
    Validate an outgoing message to client.
    
    Args:
        data: Message data dictionary
        
    Returns:
        True if valid, False otherwise
    """
    try:
        message_type = data.get("type")
        
        if message_type == MessageType.CONNECTION:
            ConnectionMessage(**data)
        elif message_type == MessageType.STATUS_UPDATE:
            StatusUpdateMessage(**data)
        elif message_type == MessageType.ERROR:
            ErrorMessage(**data)
        elif message_type == MessageType.COMPLETION:
            CompletionMessage(**data)
        elif message_type == MessageType.PONG:
            PongMessage(**data)
        elif message_type == MessageType.WARNING:
            WarningMessage(**data)
        elif message_type == MessageType.SUBSCRIPTION:
            SubscriptionResponse(**data)
        else:
            return False
            
        return True
        
    except Exception:
        return False
