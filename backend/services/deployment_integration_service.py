"""
Deployment Integration Service - Wires all components together for end-to-end deployment flow.

This service orchestrates the complete deployment workflow:
1. Natural language command → Intent extraction (LLM Service)
2. Intent → Deployment Specification (LLM Service)
3. Specification → Multi-agent orchestration (Orchestration Engine)
4. Orchestration → AWS provisioning (AWS Integration Layer)
5. Status updates → WebSocket broadcasting (WebSocket Manager)
6. Template generation and storage (Template Generator + Storage Service)
"""

import asyncio
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime
import uuid

from core.models import (
    Intent,
    DeploymentSpecification,
    DeploymentRecord,
    GraphState,
)
from services.llm_service import LLMService
from core.orchestration_engine import OrchestrationEngine
from services.template_generator import TemplateGenerator
from services.template_storage_service import TemplateStorageService
from services.logging_service import LoggingService
from services.rollback_service import RollbackService
from services.notification_service import NotificationService
from services.cost_threshold_service import CostThresholdService


class DeploymentIntegrationService:
    """
    Integrates all components for end-to-end deployment workflow.
    
    This service acts as the main orchestrator that connects:
    - LLM Service (natural language processing)
    - Orchestration Engine (multi-agent coordination)
    - Template Generator (IaC generation)
    - Template Storage Service (Firebase storage)
    - Logging Service (audit logging)
    - WebSocket Manager (real-time updates)
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        template_generator: TemplateGenerator,
        template_storage_service: TemplateStorageService,
        logging_service: LoggingService,
        rollback_service: RollbackService,
        notification_service: NotificationService,
        cost_threshold_service: CostThresholdService,
        websocket_manager: Optional[Any] = None,
        firestore_db: Optional[Any] = None
    ):
        """
        Initialize deployment integration service.
        
        Args:
            llm_service: Service for natural language processing
            template_generator: Service for IaC template generation
            template_storage_service: Service for template storage
            logging_service: Service for audit logging
            rollback_service: Service for rollback operations
            notification_service: Service for user notifications
            cost_threshold_service: Service for cost threshold management
            websocket_manager: Optional WebSocket manager for real-time updates
            firestore_db: Optional Firestore database instance
        """
        self.llm_service = llm_service
        self.template_generator = template_generator
        self.template_storage_service = template_storage_service
        self.logging_service = logging_service
        self.rollback_service = rollback_service
        self.notification_service = notification_service
        self.cost_threshold_service = cost_threshold_service
        self.websocket_manager = websocket_manager
        self.firestore_db = firestore_db
        self.aws_session = None  # Set per-request via set_aws_session()
        
        # Initialize orchestration engine with all services
        # aws_session is set per-request since it varies by tenant
        self.orchestration_engine = OrchestrationEngine(
            rollback_service=rollback_service,
            notification_service=notification_service,
            cost_threshold_service=cost_threshold_service
        )

    def set_aws_session(self, session) -> None:
        """Set the AWS session for the current request (varies by tenant)."""
        self.aws_session = session
        self.orchestration_engine.aws_session = session
    
    async def process_natural_language_command(
        self,
        command: str,
        user_id: str,
        tenant_id: str,
        context: Optional[List[Dict]] = None
    ) -> Intent:
        """
        Process natural language command and extract intent.
        
        Args:
            command: User's natural language deployment command
            user_id: User ID for logging
            tenant_id: Tenant ID for multi-tenant isolation
            context: Optional conversation context
            
        Returns:
            Extracted Intent object
            
        Raises:
            ValueError: If command processing fails
        """
        # Log command
        await self.logging_service.log_command(
            user_id=user_id,
            command=command,
            timestamp=datetime.utcnow()
        )
        
        # Process command with LLM Service
        try:
            intent = await self.llm_service.process_command(command, context)
            
            # Log successful intent extraction
            await self.logging_service.log_agent_decision(
                agent="llm_service",
                decision="intent_extracted",
                reasoning=f"Extracted intent for app_type={intent.app_type.value}, services={intent.target_services}"
            )
            
            return intent
            
        except Exception as e:
            # Log error
            await self.logging_service.log_error(
                error=e,
                context={
                    "user_id": user_id,
                    "tenant_id": tenant_id,
                    "command": command
                }
            )
            raise
    
    async def generate_deployment_specification(
        self,
        intent: Intent,
        user_id: str,
        tenant_id: str
    ) -> DeploymentSpecification:
        """
        Generate complete deployment specification from intent.
        
        Args:
            intent: Parsed intent from user command
            user_id: User ID for logging
            tenant_id: Tenant ID for multi-tenant isolation
            
        Returns:
            Complete DeploymentSpecification
            
        Raises:
            ValueError: If specification generation fails
        """
        try:
            spec = await self.llm_service.generate_deployment_spec(intent)
            
            # Add user and tenant context to configuration
            spec.intent.configuration["user_id"] = user_id
            spec.intent.configuration["tenant_id"] = tenant_id
            
            # Log successful specification generation
            await self.logging_service.log_agent_decision(
                agent="llm_service",
                decision="specification_generated",
                reasoning=f"Generated specification with {len(spec.resources)} resources"
            )
            
            return spec
            
        except Exception as e:
            # Log error
            await self.logging_service.log_error(
                error=e,
                context={
                    "user_id": user_id,
                    "tenant_id": tenant_id,
                    "intent": str(intent)
                }
            )
            raise
    
    async def execute_deployment(
        self,
        spec: DeploymentSpecification,
        user_id: str,
        tenant_id: str,
        app_id: str,
        env_id: str,
        deployment_id: Optional[str] = None,
        code_analysis: Optional[Dict[str, Any]] = None,
    ) -> DeploymentRecord:
        """
        Execute complete deployment workflow through orchestration engine.
        
        This is the main integration point that:
        1. Creates deployment record in Firestore
        2. Executes multi-agent orchestration
        3. Broadcasts status updates via WebSocket
        4. Generates and stores IaC templates
        5. Handles errors and rollback
        
        Args:
            spec: Complete deployment specification
            user_id: User ID for tracking
            tenant_id: Tenant ID for multi-tenant isolation
            app_id: Application ID
            env_id: Environment ID
            deployment_id: Optional deployment ID (generated if not provided)
            
        Returns:
            DeploymentRecord with final status
            
        Raises:
            Exception: If deployment fails
        """
        # Generate deployment ID if not provided
        if not deployment_id:
            deployment_id = str(uuid.uuid4())
        
        # Create deployment record in Firestore
        deployment_record = await self._create_deployment_record(
            deployment_id=deployment_id,
            spec=spec,
            user_id=user_id,
            tenant_id=tenant_id,
            app_id=app_id,
            env_id=env_id
        )
        
        # Send initial WebSocket notification
        if self.websocket_manager:
            await self.websocket_manager.broadcast_status(
                deployment_id=deployment_id,
                status="pending",
                progress=0,
                current_step="Deployment initiated",
                tenant_id=tenant_id
            )
            try:
                await self.websocket_manager.emit_app_message(
                    tenant_id=tenant_id,
                    app_id=app_id,
                    message={
                        "type": "app_deployment_started",
                        "app_id": app_id,
                        "deployment_id": deployment_id,
                        "status": "pending",
                        "progress": 0,
                        "current_step": "Deployment initiated",
                        "trigger": spec.intent.configuration.get("trigger", "manual") if (spec and spec.intent and spec.intent.configuration) else "manual",
                        "timestamp": datetime.utcnow().isoformat(),
                    }
                )
            except Exception as exc:
                print(f"Warning: app websocket message failed: {exc}")
        
        # Define status update callback for WebSocket broadcasting
        async def on_status_update(message: str, progress: int):
            """Broadcast status updates to WebSocket clients with tenant isolation."""
            # Determine status based on progress
            if progress == 0:
                status = "initializing"
            elif progress < 100:
                status = "in_progress"
            else:
                status = "deploying"
            
            # Update deployment record in Firestore
            await self._update_deployment_status(
                deployment_id=deployment_id,
                status=status,
                progress=progress,
                current_step=message
            )
            
            # Broadcast via WebSocket with tenant isolation
            if self.websocket_manager:
                await self.websocket_manager.broadcast_status(
                    deployment_id=deployment_id,
                    status=status,
                    progress=progress,
                    current_step=message,
                    tenant_id=tenant_id
                )
                try:
                    await self.websocket_manager.emit_app_message(
                        tenant_id=tenant_id,
                        app_id=app_id,
                        message={
                            "type": "app_status_update",
                            "app_id": app_id,
                            "deployment_id": deployment_id,
                            "status": status,
                            "progress": progress,
                            "current_step": message,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    )
                except Exception as exc:
                    print(f"Warning: app websocket update failed: {exc}")
        
        try:
            # Execute deployment through orchestration engine.
            # Fix #5: forward repository code analysis so AI agents (planner,
            # security, cost, monitoring) can actually use it.
            # Fix #8: pass the per-request AWS session via parameter rather
            # than mutating engine state.
            final_state = await self.orchestration_engine.execute_deployment(
                spec=spec,
                on_status_update=on_status_update,
                deployment_id=deployment_id,
                user_id=user_id,
                code_analysis=code_analysis,
                aws_session=self.aws_session,
            )

            # Fix #3: a graph that exits via the approval gate is *not* a
            # successful deployment. Detect that case and persist a
            # ``pending_approval`` / ``rejected`` status without generating
            # templates or sending a success notification.
            approval_outcome = final_state.get("approval_outcome")
            if final_state.get("user_approval") is not True:
                if approval_outcome == "rejected":
                    final_status = "rejected"
                    step_msg = "Deployment rejected by user"
                else:
                    final_status = "pending_approval"
                    step_msg = "Awaiting user approval (cost threshold)"
                await self._update_deployment_status(
                    deployment_id=deployment_id,
                    status=final_status,
                    progress=final_state.get("progress", 0),
                    current_step=step_msg,
                )
                if self.websocket_manager:
                    await self.websocket_manager.broadcast_status(
                        deployment_id=deployment_id,
                        status=final_status,
                        progress=final_state.get("progress", 0),
                        current_step=step_msg,
                        tenant_id=tenant_id,
                    )
                    try:
                        await self.websocket_manager.emit_app_message(
                            tenant_id=tenant_id,
                            app_id=app_id,
                            message={
                                "type": "app_status_update",
                                "app_id": app_id,
                                "deployment_id": deployment_id,
                                "status": final_status,
                                "progress": final_state.get("progress", 0),
                                "current_step": step_msg,
                                "timestamp": datetime.utcnow().isoformat(),
                            }
                        )
                    except Exception as exc:
                        print(f"Warning: app websocket approval status update failed: {exc}")
                # Build a lightweight DeploymentRecord without storing fake templates.
                return await self._build_pending_record(
                    deployment_id=deployment_id,
                    spec=spec,
                    user_id=user_id,
                    tenant_id=tenant_id,
                    app_id=app_id,
                    env_id=env_id,
                    final_state=final_state,
                    final_status=final_status,
                    step_msg=step_msg,
                )

            # Generate IaC templates after successful deployment
            cloudformation_template = await self.template_generator.generate_cloudformation(spec)
            terraform_template = await self.template_generator.generate_terraform(spec)
            
            # Store templates in Firebase
            cf_url = await self.template_storage_service.store_template(
                deployment_id=deployment_id,
                template_content=cloudformation_template,
                template_format="cloudformation",
                tenant_id=tenant_id
            )
            
            tf_url = await self.template_storage_service.store_template(
                deployment_id=deployment_id,
                template_content=terraform_template,
                template_format="terraform",
                tenant_id=tenant_id
            )
            
            # Update deployment record with final status and template URLs
            deployment_record = await self._finalize_deployment_record(
                deployment_id=deployment_id,
                final_state=final_state,
                cloudformation_url=cf_url,
                terraform_url=tf_url
            )
            
            # Send success notification
            if self.notification_service:
                await self.notification_service.send_deployment_success(
                    user_id=user_id,
                    deployment_id=deployment_id,
                    cloudwatch_dashboard_url=final_state.get("monitoring_config", {}).get("dashboard_url")
                )
            
            # Send WebSocket completion notification
            if self.websocket_manager:
                await self.websocket_manager.broadcast_completion(
                    deployment_id=deployment_id,
                    success=True,
                    message="Deployment completed successfully",
                    result_data={
                        "cloudformation_url": cf_url,
                        "terraform_url": tf_url,
                        "dashboard_url": final_state.get("monitoring_config", {}).get("dashboard_url")
                    },
                    tenant_id=tenant_id
                )
                try:
                    await self.websocket_manager.emit_app_message(
                        tenant_id=tenant_id,
                        app_id=app_id,
                        message={
                            "type": "app_deployment_completed",
                            "app_id": app_id,
                            "deployment_id": deployment_id,
                            "status": "succeeded",
                            "progress": 100,
                            "current_step": "Deployment completed successfully",
                            "success": True,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    )
                except Exception as exc:
                    print(f"Warning: app websocket completion failed: {exc}")
            
            return deployment_record
            
        except Exception as e:
            # Update deployment record with error
            await self._update_deployment_status(
                deployment_id=deployment_id,
                status="failed",
                progress=0,
                current_step="Deployment failed",
                error_details=str(e)
            )
            
            # Log error
            await self.logging_service.log_error(
                error=e,
                context={
                    "deployment_id": deployment_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
            )
            
            # Send failure notification
            if self.notification_service:
                await self.notification_service.send_deployment_failure(
                    user_id=user_id,
                    deployment_id=deployment_id,
                    error_message=str(e)
                )
            
            # Send WebSocket error notification
            if self.websocket_manager:
                await self.websocket_manager.broadcast_error(
                    deployment_id=deployment_id,
                    error_message=str(e),
                    error_details={"error_type": type(e).__name__},
                    tenant_id=tenant_id
                )
                try:
                    await self.websocket_manager.emit_app_message(
                        tenant_id=tenant_id,
                        app_id=app_id,
                        message={
                            "type": "app_deployment_completed",
                            "app_id": app_id,
                            "deployment_id": deployment_id,
                            "status": "failed",
                            "progress": 0,
                            "current_step": "Deployment failed",
                            "success": False,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    )
                except Exception as exc:
                    print(f"Warning: app websocket error notification failed: {exc}")
            
            raise
    
    async def _create_deployment_record(
        self,
        deployment_id: str,
        spec: DeploymentSpecification,
        user_id: str,
        tenant_id: str,
        app_id: str,
        env_id: str
    ) -> DeploymentRecord:
        """Create initial deployment record in Firestore."""
        if not self.firestore_db:
            # Return mock record if Firestore not configured
            return DeploymentRecord(
                id=deployment_id,
                tenant_id=tenant_id,
                user_id=user_id,
                app_id=app_id,
                env_id=env_id,
                plan_id="",
                specification=spec,
                status="pending",
                progress=0,
                current_step="Initializing deployment",
                provisioned_resources=[],
                cost_estimate={},
                template=None,
                terraform_state_ref=None,
                cloudwatch_dashboard_url=None,
                aws_region=spec.intent.configuration.get("region", "us-east-1"),
                infra_version=1,
                rollback_of_deployment_id=None,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                completed_at=None,
                error_details=None
            )
        
        # Create record in Firestore
        deployment_data = {
            "id": deployment_id,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "app_id": app_id,
            "env_id": env_id,
            "plan_id": "",
            "status": "pending",
            "progress": 0,
            "current_step": "Initializing deployment",
            "aws_region": spec.intent.configuration.get("region", "us-east-1"),
            "infra_version": 1,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "start_time": datetime.utcnow()
        }
        
        await asyncio.to_thread(
            self.firestore_db.collection("deployments").document(deployment_id).set,
            deployment_data
        )

        return DeploymentRecord(
            id=deployment_id,
            tenant_id=tenant_id,
            user_id=user_id,
            app_id=app_id,
            env_id=env_id,
            plan_id="",
            specification=spec,
            status="pending",
            progress=0,
            current_step="Initializing deployment",
            provisioned_resources=[],
            cost_estimate={},
            template=None,
            terraform_state_ref=None,
            cloudwatch_dashboard_url=None,
            aws_region=spec.intent.configuration.get("region", "us-east-1"),
            infra_version=1,
            rollback_of_deployment_id=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            completed_at=None,
            error_details=None
        )
    
    async def _update_deployment_status(
        self,
        deployment_id: str,
        status: str,
        progress: int,
        current_step: str,
        error_details: Optional[str] = None
    ):
        """Update deployment status in Firestore."""
        if not self.firestore_db:
            return
        
        update_data = {
            "status": status,
            "progress": progress,
            "current_step": current_step,
            "updated_at": datetime.utcnow()
        }
        
        if error_details:
            update_data["error_details"] = error_details
        
        if status in ["succeeded", "failed", "rolled_back"]:
            update_data["completed_at"] = datetime.utcnow()
            update_data["end_time"] = datetime.utcnow()
        
        await asyncio.to_thread(
            self.firestore_db.collection("deployments").document(deployment_id).update,
            update_data
        )

    async def _finalize_deployment_record(
        self,
        deployment_id: str,
        final_state: GraphState,
        cloudformation_url: str,
        terraform_url: str
    ) -> DeploymentRecord:
        """Finalize deployment record with results."""
        # Determine final status from state
        has_errors = bool(final_state.get("errors"))
        final_status = "failed" if has_errors else "succeeded"
        final_step = f"Deployment failed: {'; '.join(final_state['errors'][:3])}" if has_errors else "Deployment complete"
        error_details = "; ".join(final_state.get("errors", [])) if has_errors else None

        if not self.firestore_db:
            # Return mock record if Firestore not configured
            return DeploymentRecord(
                id=deployment_id,
                tenant_id="",
                user_id="",
                app_id="",
                env_id="",
                plan_id="",
                specification=final_state["deployment_spec"],
                status=final_status,
                progress=100 if not has_errors else final_state.get("progress", 0),
                current_step=final_step,
                provisioned_resources=final_state.get("provisioned_resources", []),
                cost_estimate=final_state.get("cost_estimate", {}),
                template=cloudformation_url,
                terraform_state_ref=terraform_url,
                cloudwatch_dashboard_url=final_state.get("monitoring_config", {}).get("dashboard_url"),
                aws_region="us-east-1",
                infra_version=1,
                rollback_of_deployment_id=None,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
                error_details=error_details
            )

        # Update Firestore record
        update_data = {
            "status": final_status,
            "progress": 100 if not has_errors else final_state.get("progress", 0),
            "current_step": final_step,
            "provisioned_resources": final_state.get("provisioned_resources", []),
            "cost_estimate": final_state.get("cost_estimate", {}),
            "cloudformation_template_url": cloudformation_url,
            "terraform_template_url": terraform_url,
            "cloudwatch_dashboard_url": final_state.get("monitoring_config", {}).get("dashboard_url"),
            "completed_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "end_time": datetime.utcnow()
        }
        if error_details:
            update_data["error"] = error_details
        
        await asyncio.to_thread(
            self.firestore_db.collection("deployments").document(deployment_id).update,
            update_data
        )

        # Fetch and return updated record
        doc = await asyncio.to_thread(
            self.firestore_db.collection("deployments").document(deployment_id).get
        )
        data = doc.to_dict()
        
        return DeploymentRecord(
            id=deployment_id,
            tenant_id=data.get("tenant_id", ""),
            user_id=data.get("user_id", ""),
            app_id=data.get("app_id", ""),
            env_id=data.get("env_id", ""),
            plan_id=data.get("plan_id", ""),
            specification=final_state["deployment_spec"],
            status=data.get("status", "succeeded"),
            progress=data.get("progress", 100),
            current_step=data.get("current_step", ""),
            provisioned_resources=data.get("provisioned_resources", []),
            cost_estimate=data.get("cost_estimate", {}),
            template=cloudformation_url,
            terraform_state_ref=terraform_url,
            cloudwatch_dashboard_url=data.get("cloudwatch_dashboard_url"),
            aws_region=data.get("aws_region", "us-east-1"),
            infra_version=data.get("infra_version", 1),
            rollback_of_deployment_id=data.get("rollback_of_deployment_id"),
            created_at=data.get("created_at", datetime.utcnow()),
            updated_at=data.get("updated_at", datetime.utcnow()),
            completed_at=data.get("completed_at"),
            error_details=data.get("error_details")
        )
    
    async def _build_pending_record(
        self,
        deployment_id: str,
        spec: DeploymentSpecification,
        user_id: str,
        tenant_id: str,
        app_id: str,
        env_id: str,
        final_state: GraphState,
        final_status: str,
        step_msg: str,
    ) -> DeploymentRecord:
        """Build a DeploymentRecord for an approval-pending or rejected run.

        We deliberately do not generate templates or send a "deployment
        succeeded" notification here — nothing was actually provisioned.
        """
        return DeploymentRecord(
            id=deployment_id,
            tenant_id=tenant_id,
            user_id=user_id,
            app_id=app_id,
            env_id=env_id,
            plan_id="",
            specification=spec,
            status=final_status,
            progress=final_state.get("progress", 0),
            current_step=step_msg,
            provisioned_resources=final_state.get("provisioned_resources", []),
            cost_estimate=final_state.get("cost_estimate", {}),
            template=None,
            terraform_state_ref=None,
            cloudwatch_dashboard_url=None,
            aws_region=spec.intent.configuration.get("region", "us-east-1"),
            infra_version=1,
            rollback_of_deployment_id=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            completed_at=None,
            error_details=None,
        )

    async def execute_end_to_end_deployment(
        self,
        command: str,
        user_id: str,
        tenant_id: str,
        app_id: str,
        env_id: str,
        context: Optional[List[Dict]] = None,
        deployment_id: Optional[str] = None,
        code_analysis: Optional[Dict[str, Any]] = None,
    ) -> DeploymentRecord:
        """
        Execute complete end-to-end deployment from natural language command.
        
        This is the highest-level integration method that orchestrates:
        1. Natural language command → Intent
        2. Intent → Deployment Specification
        3. Specification → Orchestration → AWS Provisioning
        4. Real-time status updates via WebSocket
        5. Template generation and storage
        
        Args:
            command: User's natural language deployment command
            user_id: User ID for tracking
            tenant_id: Tenant ID for multi-tenant isolation
            app_id: Application ID
            env_id: Environment ID
            context: Optional conversation context
            
        Returns:
            Final DeploymentRecord with all results
            
        Raises:
            Exception: If any step fails
        """
        # Step 1: Process natural language command → Intent
        intent = await self.process_natural_language_command(
            command=command,
            user_id=user_id,
            tenant_id=tenant_id,
            context=context
        )
        
        # Step 2: Generate deployment specification from intent
        spec = await self.generate_deployment_specification(
            intent=intent,
            user_id=user_id,
            tenant_id=tenant_id
        )
        
        # Step 3: Execute deployment through orchestration engine
        deployment_record = await self.execute_deployment(
            spec=spec,
            user_id=user_id,
            tenant_id=tenant_id,
            app_id=app_id,
            env_id=env_id,
            deployment_id=deployment_id,
            code_analysis=code_analysis,
        )

        return deployment_record
