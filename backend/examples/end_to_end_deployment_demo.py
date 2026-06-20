"""
End-to-End Deployment Flow Demonstration

This script demonstrates the complete deployment workflow:
1. Natural language command → Intent extraction
2. Intent → Deployment Specification generation
3. Specification → Multi-agent orchestration
4. Orchestration → AWS provisioning (mocked)
5. Real-time status updates
6. Template generation and storage

Run this script to see the complete integration in action.
"""

import asyncio
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from services.deployment_integration_service import DeploymentIntegrationService
from services.llm_service import LLMService
from services.template_generator import TemplateGenerator
from services.template_storage_service import TemplateStorageService
from services.logging_service import LoggingService
from services.rollback_service import RollbackService
from services.notification_service import NotificationService
from services.cost_threshold_service import CostThresholdService


async def demo_end_to_end_deployment():
    """
    Demonstrate complete end-to-end deployment flow.
    """
    print("=" * 80)
    print("DevOps AI Agent - End-to-End Deployment Flow Demo")
    print("=" * 80)
    print()
    
    # Initialize services
    print("Step 1: Initializing services...")
    llm_service = LLMService()
    template_generator = TemplateGenerator(llm_service=llm_service)
    template_storage_service = TemplateStorageService()
    logging_service = LoggingService()
    rollback_service = RollbackService()
    notification_service = NotificationService()
    cost_threshold_service = CostThresholdService()
    
    # Initialize integration service
    integration_service = DeploymentIntegrationService(
        llm_service=llm_service,
        template_generator=template_generator,
        template_storage_service=template_storage_service,
        logging_service=logging_service,
        rollback_service=rollback_service,
        notification_service=notification_service,
        cost_threshold_service=cost_threshold_service,
        websocket_manager=None,  # No WebSocket for demo
        firestore_db=None  # No Firestore for demo
    )
    print("✓ Services initialized")
    print()
    
    # Step 2: Process natural language command
    print("Step 2: Processing natural language command...")
    command = "Deploy a Node.js application with PostgreSQL database to AWS"
    print(f"Command: '{command}'")
    print()
    
    try:
        intent = await integration_service.process_natural_language_command(
            command=command,
            user_id="demo_user_123",
            tenant_id="demo_tenant_456",
            context=None
        )
        print(f"✓ Intent extracted:")
        print(f"  - App Type: {intent.app_type.value}")
        print(f"  - Target Services: {', '.join(intent.target_services)}")
        print(f"  - Configuration: {intent.configuration}")
        print(f"  - Ambiguous: {intent.is_ambiguous}")
        if intent.clarification_needed:
            print(f"  - Clarification Needed: {intent.clarification_needed}")
        print()
    except Exception as e:
        print(f"✗ Failed to extract intent: {e}")
        return
    
    # Step 3: Generate deployment specification
    print("Step 3: Generating deployment specification...")
    try:
        spec = await integration_service.generate_deployment_specification(
            intent=intent,
            user_id="demo_user_123",
            tenant_id="demo_tenant_456"
        )
        print(f"✓ Deployment specification generated:")
        print(f"  - Resources: {len(spec.resources)} resources")
        print(f"  - Security Config: {len(spec.security_config)} items")
        print(f"  - Monitoring Config: {len(spec.monitoring_config)} items")
        if spec.estimated_cost:
            print(f"  - Estimated Cost: ${spec.estimated_cost:.2f}/month")
        print()
    except Exception as e:
        print(f"✗ Failed to generate specification: {e}")
        return
    
    # Step 4: Execute deployment through orchestration engine
    print("Step 4: Executing deployment through multi-agent orchestration...")
    print("(This will go through: Planner → Security → Cost Optimizer → Approval Gate → Infrastructure → Monitoring)")
    print()
    
    try:
        deployment_record = await integration_service.execute_deployment(
            spec=spec,
            user_id="demo_user_123",
            tenant_id="demo_tenant_456",
            app_id="demo_app_789",
            env_id="demo_env_101",
            deployment_id="demo_deployment_202"
        )
        
        print(f"✓ Deployment completed:")
        print(f"  - Deployment ID: {deployment_record.id}")
        print(f"  - Status: {deployment_record.status}")
        print(f"  - Progress: {deployment_record.progress}%")
        print(f"  - Current Step: {deployment_record.current_step}")
        print(f"  - Provisioned Resources: {len(deployment_record.provisioned_resources)}")
        if deployment_record.cloudwatch_dashboard_url:
            print(f"  - CloudWatch Dashboard: {deployment_record.cloudwatch_dashboard_url}")
        if deployment_record.template:
            print(f"  - CloudFormation Template: {deployment_record.template}")
        if deployment_record.terraform_state_ref:
            print(f"  - Terraform Template: {deployment_record.terraform_state_ref}")
        print()
    except Exception as e:
        print(f"✗ Deployment failed: {e}")
        print()
        return
    
    # Step 5: Summary
    print("=" * 80)
    print("Deployment Flow Summary")
    print("=" * 80)
    print()
    print("✓ Natural language command processed successfully")
    print("✓ Intent extracted from command")
    print("✓ Deployment specification generated")
    print("✓ Multi-agent orchestration completed")
    print("✓ AWS resources provisioned (mocked)")
    print("✓ CloudWatch monitoring configured")
    print("✓ IaC templates generated and stored")
    print()
    print("The complete end-to-end deployment flow is working!")
    print()


async def demo_with_error_handling():
    """
    Demonstrate deployment flow with error handling and rollback.
    """
    print("=" * 80)
    print("DevOps AI Agent - Error Handling & Rollback Demo")
    print("=" * 80)
    print()
    
    # This would demonstrate:
    # 1. Deployment failure at infrastructure provisioning
    # 2. Automatic rollback triggered
    # 3. Resources cleaned up in reverse order
    # 4. User notified of failure
    # 5. Error logged for audit
    
    print("(Error handling demo - to be implemented with actual AWS integration)")
    print()


async def demo_cost_approval_gate():
    """
    Demonstrate cost approval gate functionality.
    """
    print("=" * 80)
    print("DevOps AI Agent - Cost Approval Gate Demo")
    print("=" * 80)
    print()
    
    # This would demonstrate:
    # 1. Deployment specification with high estimated cost
    # 2. Cost exceeds user's threshold
    # 3. Deployment paused at approval gate
    # 4. User notified for approval
    # 5. User approves/rejects
    # 6. Deployment continues or stops
    
    print("(Cost approval gate demo - to be implemented with user interaction)")
    print()


async def demo_websocket_updates():
    """
    Demonstrate real-time WebSocket status updates.
    """
    print("=" * 80)
    print("DevOps AI Agent - Real-Time WebSocket Updates Demo")
    print("=" * 80)
    print()
    
    # This would demonstrate:
    # 1. WebSocket connection established
    # 2. Deployment starts
    # 3. Status updates broadcast in real-time:
    #    - Planning complete (20%)
    #    - Security validated (40%)
    #    - Cost estimated (60%)
    #    - Infrastructure provisioned (80%)
    #    - Monitoring configured (100%)
    # 4. Client receives updates with <1 second latency
    
    print("(WebSocket updates demo - to be implemented with WebSocket server)")
    print()


if __name__ == "__main__":
    print()
    print("Running End-to-End Deployment Flow Demo...")
    print()
    
    # Run main demo
    asyncio.run(demo_end_to_end_deployment())
    
    # Uncomment to run additional demos:
    # asyncio.run(demo_with_error_handling())
    # asyncio.run(demo_cost_approval_gate())
    # asyncio.run(demo_websocket_updates())
