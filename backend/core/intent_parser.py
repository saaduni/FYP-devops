"""Intent parser for serializing and deserializing deployment specifications."""

import json
from typing import Any, Dict
from core.models import (
    AppType,
    Intent,
    DeploymentSpecification,
)


class IntentParser:
    """Handles serialization/deserialization of deployment specifications."""

    def serialize(self, spec: DeploymentSpecification) -> str:
        """
        Serialize DeploymentSpecification to JSON string.

        Args:
            spec: Deployment specification to serialize

        Returns:
            JSON string representation
        """
        spec_dict = {
            "intent": {
                "app_type": spec.intent.app_type.value,
                "target_services": spec.intent.target_services,
                "configuration": spec.intent.configuration,
                "is_ambiguous": spec.intent.is_ambiguous,
                "clarification_needed": spec.intent.clarification_needed,
            },
            "resources": spec.resources,
            "security_config": spec.security_config,
            "monitoring_config": spec.monitoring_config,
            "estimated_cost": spec.estimated_cost,
        }
        return json.dumps(spec_dict)

    def deserialize(self, json_str: str) -> DeploymentSpecification:
        """
        Deserialize JSON string to DeploymentSpecification.

        Args:
            json_str: JSON string to parse

        Returns:
            DeploymentSpecification object

        Raises:
            ValueError: If JSON is invalid or missing required fields
        """
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON: {e}")

        # Validate required fields
        if "intent" not in data:
            raise ValueError("Missing required field: intent")
        if "resources" not in data:
            raise ValueError("Missing required field: resources")
        if "security_config" not in data:
            raise ValueError("Missing required field: security_config")
        if "monitoring_config" not in data:
            raise ValueError("Missing required field: monitoring_config")

        intent_data = data["intent"]
        
        # Validate intent fields
        if "app_type" not in intent_data:
            raise ValueError("Missing required field: intent.app_type")
        if "target_services" not in intent_data:
            raise ValueError("Missing required field: intent.target_services")
        if "configuration" not in intent_data:
            raise ValueError("Missing required field: intent.configuration")

        # Parse app_type enum
        try:
            app_type = AppType(intent_data["app_type"])
        except ValueError:
            raise ValueError(f"Invalid app_type: {intent_data['app_type']}")

        # Create Intent object
        intent = Intent(
            app_type=app_type,
            target_services=intent_data["target_services"],
            configuration=intent_data["configuration"],
            is_ambiguous=intent_data.get("is_ambiguous", False),
            clarification_needed=intent_data.get("clarification_needed"),
        )

        # Create DeploymentSpecification object
        return DeploymentSpecification(
            intent=intent,
            resources=data["resources"],
            security_config=data["security_config"],
            monitoring_config=data["monitoring_config"],
            estimated_cost=data.get("estimated_cost"),
        )
