"""Template download endpoints for serving infrastructure templates.

This module provides secure endpoints for:
- Downloading CloudFormation and Terraform templates
- Validating download tokens
- Tracking download metrics
"""

from fastapi import APIRouter, HTTPException, status, Query, Response
from fastapi.responses import PlainTextResponse
from typing import Optional
import os

# Import the template storage service
from services.template_storage_service import TemplateStorageService

templates_router = APIRouter()

# Initialize template storage service
firebase_creds_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
template_storage = TemplateStorageService(firebase_credentials_path=firebase_creds_path)


@templates_router.get("/download/{template_id}")
async def download_template(
    template_id: str,
    token: str = Query(..., description="Download token for authentication")
):
    """
    Download a template by ID with secure token validation.
    
    This endpoint serves generated CloudFormation YAML or Terraform HCL templates
    via secure download links. The download token is validated before serving the file.
    
    Implements Requirement 6.5:
    - Serves templates via secure download link
    - Supports CloudFormation and Terraform formats
    
    Args:
        template_id: Unique identifier for the template
        token: Secure download token for authentication
        
    Returns:
        PlainTextResponse containing the template content with appropriate
        Content-Type and Content-Disposition headers
        
    Raises:
        HTTPException 404: If template not found or token invalid
        HTTPException 410: If template has expired
        HTTPException 500: If retrieval fails
    """
    try:
        # Retrieve template with token validation
        template_data = await template_storage.get_template(template_id, token)
        
        if not template_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Template not found or invalid download token"
            )
        
        # Check if template has expired
        expires_at = template_data.get("expires_at")
        if expires_at:
            from datetime import datetime
            if expires_at < datetime.utcnow():
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Download link has expired"
                )
        
        # Get template content and format
        template_content = template_data.get("template_content", "")
        template_format = template_data.get("template_format", "terraform")
        
        # Determine file extension and content type
        if template_format == "cloudformation":
            file_extension = "yaml"
            content_type = "application/x-yaml"
        else:  # terraform
            file_extension = "tf"
            content_type = "text/plain"
        
        # Generate filename
        deployment_id = template_data.get("deployment_id", "unknown")
        filename = f"infrastructure-{deployment_id}.{file_extension}"
        
        # Return template content with appropriate headers
        return Response(
            content=template_content,
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve template"
        )


@templates_router.get("/info/{template_id}")
async def get_template_info(
    template_id: str,
    token: str = Query(..., description="Download token for authentication")
):
    """
    Get template metadata without downloading the content.
    
    Useful for displaying template information before download.
    
    Args:
        template_id: Unique identifier for the template
        token: Secure download token for authentication
        
    Returns:
        Dict containing template metadata:
        - template_id: Template identifier
        - deployment_id: Associated deployment ID
        - template_format: Format (cloudformation or terraform)
        - created_at: When template was created
        - expires_at: When download link expires
        - download_count: Number of times downloaded
        - last_downloaded_at: Last download timestamp
        
    Raises:
        HTTPException 404: If template not found or token invalid
        HTTPException 500: If retrieval fails
    """
    try:
        # Retrieve template with token validation
        template_data = await template_storage.get_template(template_id, token)
        
        if not template_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Template not found or invalid download token"
            )
        
        # Return metadata (excluding template content)
        return {
            "template_id": template_data.get("template_id"),
            "deployment_id": template_data.get("deployment_id"),
            "template_format": template_data.get("template_format"),
            "created_at": template_data.get("created_at").isoformat() if template_data.get("created_at") else None,
            "expires_at": template_data.get("expires_at").isoformat() if template_data.get("expires_at") else None,
            "download_count": template_data.get("download_count", 0),
            "last_downloaded_at": template_data.get("last_downloaded_at").isoformat() if template_data.get("last_downloaded_at") else None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve template information"
        )
