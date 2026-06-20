"""Security Agent for enforcing security best practices and IAM policies."""

import os
from typing import Any, Dict, List, Optional
from core.models import DeploymentSpecification
try:
    from core.log_streamer import FirestoreLogStreamer
except ImportError:
    try:
        from backend.core.log_streamer import FirestoreLogStreamer
    except ImportError:
        class FirestoreLogStreamer:
            @staticmethod
            def log(*args, **kwargs): pass


class SecurityViolationError(Exception):
    """Exception raised when critical security issues are found."""
    pass


class SecurityAgent:
    """Enforces security best practices and IAM policies using AI."""
    
    def __init__(self, audit_logger: Optional[Any] = None, ai_service=None):
        """
        Initialize Security Agent.
        
        Args:
            audit_logger: Security audit logger for tracking decisions
            ai_service: Optional AI service for intelligent validation
        """
        self.audit_logger = audit_logger
        self.ai_service = ai_service

    async def validate(
        self,
        spec: DeploymentSpecification,
        deployment_plan: Optional[Dict[str, Any]] = None,
        code_analysis: Optional[Dict[str, Any]] = None,
        deployment_id: str = ""
    ) -> Dict[str, Any]:
        """
        Validate security requirements using AI.

        Returns:
            Validation result with any security violations

        Raises:
            SecurityViolationError: If critical security issues found
        """
        # AI security validation enabled by default
        use_ai_security = os.getenv("USE_AI_SECURITY_VALIDATION", "true").lower() in ("1", "true", "yes")

        if use_ai_security and self.ai_service and deployment_plan and code_analysis:
            FirestoreLogStreamer.log(deployment_id, "security", "Analyzing planned infrastructure and code for IAM least-privilege, network exposure, and encryption standards...")
            try:
                ai_validation = await self.ai_service.security_validation_decision(
                    deployment_plan=deployment_plan,
                    code_analysis=code_analysis
                )
                
                ai_validation["validated_at"] = "timestamp"
                
                reasoning = ai_validation.get('reasoning', '')
                score = ai_validation.get('security_score', 0)
                
                if not ai_validation.get("passed"):
                    FirestoreLogStreamer.log(deployment_id, "security", f"Score {score}/100. Violations detected: {ai_validation.get('violations')}", level="error")
                else:
                    FirestoreLogStreamer.log(deployment_id, "security", f"Score {score}/100. Validation passed. {reasoning}")
                
                return ai_validation
                
            except Exception as e:
                FirestoreLogStreamer.log(deployment_id, "security", f"AI security validation failed, falling back to rule-based engine: {e}", level="warning")
        else:
            FirestoreLogStreamer.log(deployment_id, "security", "AI Engine unavailable or disabled, executing standard rule-based heuristic validation.")
        
        # Fallback to rule-based validation
        violations = []
        warnings = []

        # Validate IAM policies
        iam_violations = self._validate_iam_policies(spec.security_config)
        violations.extend(iam_violations)

        # Validate security groups
        sg_violations = self._validate_security_groups(spec.security_config)
        violations.extend(sg_violations)

        # Validate encryption settings
        encryption_violations = self._validate_encryption(spec.security_config)
        violations.extend(encryption_violations)

        # Validate public access settings
        public_access_warnings = self._validate_public_access(spec.security_config)
        warnings.extend(public_access_warnings)

        return {
            "passed": len(violations) == 0,
            "violations": violations,
            "warnings": warnings,
            "validated_at": "timestamp",
            "security_score": self._calculate_security_score(violations, warnings),
            "reasoning": "Rule-based deterministic validation"
        }

    def _validate_iam_policies(
        self,
        security_config: Dict[str, Any]
    ) -> List[str]:
        """
        Validate IAM policies follow least privilege principle.

        Args:
            security_config: Security configuration from deployment spec

        Returns:
            List of IAM policy violations
        """
        violations = []
        iam_policies = security_config.get("iam_policies", [])

        for policy in iam_policies:
            policy_name = policy.get("name", "unnamed")

            # Check for wildcard permissions
            statements = policy.get("statements", [])
            for statement in statements:
                actions = statement.get("actions", [])
                resources = statement.get("resources", [])

                # Flag overly permissive actions
                if "*" in actions or "iam:*" in actions:
                    violations.append(
                        f"IAM policy '{policy_name}' uses wildcard actions (*), "
                        "violating least privilege principle"
                    )

                # Flag overly permissive resources
                if "*" in resources:
                    violations.append(
                        f"IAM policy '{policy_name}' uses wildcard resources (*), "
                        "violating least privilege principle"
                    )

                # Check for dangerous permissions
                dangerous_actions = [
                    "iam:CreateUser",
                    "iam:CreateRole",
                    "iam:PutUserPolicy",
                    "iam:PutRolePolicy",
                    "iam:AttachUserPolicy",
                    "iam:AttachRolePolicy",
                ]
                for action in actions:
                    if action in dangerous_actions:
                        violations.append(
                            f"IAM policy '{policy_name}' contains dangerous action '{action}'"
                        )

        return violations

    def _validate_security_groups(
        self,
        security_config: Dict[str, Any]
    ) -> List[str]:
        """
        Validate security group rules for minimal required access.

        Args:
            security_config: Security configuration from deployment spec

        Returns:
            List of security group violations
        """
        violations = []
        security_groups = security_config.get("security_groups", [])

        for sg in security_groups:
            sg_name = sg.get("name", "unnamed")
            # Support both formats: spec uses "rules"/"source", old format uses "ingress_rules"/"cidr_blocks"
            rules = sg.get("rules", sg.get("ingress_rules", []))

            for rule in rules:
                # Normalize CIDR source — spec uses "source", old format uses "cidr_blocks"
                source = rule.get("source", None)
                cidr_blocks = rule.get("cidr_blocks", [])
                if source:
                    cidr_blocks = [source] if isinstance(source, str) else source

                # Normalize port fields — spec uses "port", old format uses "from_port"/"to_port"
                port = rule.get("port", rule.get("from_port", "unknown"))
                from_port = rule.get("from_port", port)
                to_port = rule.get("to_port", port)
                protocol = rule.get("protocol", "unknown")

                # Check for overly permissive CIDR blocks
                if "0.0.0.0/0" in cidr_blocks:
                    # Allow 0.0.0.0/0 for HTTP/HTTPS only
                    if port not in [80, 443, "80", "443"]:
                        violations.append(
                            f"Security group '{sg_name}' allows access from 0.0.0.0/0 "
                            f"on port {port} ({protocol}), which is overly permissive"
                        )

                # Check for SSH/RDP open to the world
                if from_port == 22 or to_port == 22:
                    if "0.0.0.0/0" in cidr_blocks:
                        violations.append(
                            f"Security group '{sg_name}' allows SSH (port 22) from 0.0.0.0/0, "
                            "which is a critical security risk"
                        )

                if from_port == 3389 or to_port == 3389:
                    if "0.0.0.0/0" in cidr_blocks:
                        violations.append(
                            f"Security group '{sg_name}' allows RDP (port 3389) from 0.0.0.0/0, "
                            "which is a critical security risk"
                        )

        return violations

    def _validate_encryption(
        self,
        security_config: Dict[str, Any]
    ) -> List[str]:
        """
        Validate encryption settings for data at rest and in transit.

        Args:
            security_config: Security configuration from deployment spec

        Returns:
            List of encryption violations
        """
        violations = []

        # Check S3 encryption
        s3_config = security_config.get("s3", {})
        if s3_config and not s3_config.get("encryption_enabled", False):
            violations.append("S3 buckets must have encryption enabled")

        # Check RDS encryption
        rds_config = security_config.get("rds", {})
        if rds_config and not rds_config.get("storage_encrypted", False):
            violations.append("RDS instances must have storage encryption enabled")

        # Check EBS encryption
        ebs_config = security_config.get("ebs", {})
        if ebs_config and not ebs_config.get("encrypted", False):
            violations.append("EBS volumes must be encrypted")

        return violations

    def _validate_public_access(
        self,
        security_config: Dict[str, Any]
    ) -> List[str]:
        """
        Validate public access settings and provide warnings.

        Args:
            security_config: Security configuration from deployment spec

        Returns:
            List of public access warnings
        """
        warnings = []

        # Check S3 public access
        s3_config = security_config.get("s3", {})
        if s3_config.get("public_access_enabled", False):
            warnings.append(
                "S3 bucket has public access enabled. "
                "Ensure this is intentional and data is not sensitive."
            )

        # Check RDS public accessibility
        rds_config = security_config.get("rds", {})
        if rds_config.get("publicly_accessible", False):
            warnings.append(
                "RDS instance is publicly accessible. "
                "Consider using private subnets for databases."
            )

        return warnings

    def _calculate_security_score(
        self,
        violations: List[str],
        warnings: List[str]
    ) -> int:
        """
        Calculate security score (0-100) based on violations and warnings.

        Args:
            violations: List of security violations
            warnings: List of security warnings

        Returns:
            Security score from 0 (worst) to 100 (best)
        """
        # Start with perfect score
        score = 100

        # Deduct points for violations (10 points each)
        score -= len(violations) * 10

        # Deduct points for warnings (5 points each)
        score -= len(warnings) * 5

        # Ensure score doesn't go below 0
        return max(0, score)

    def enforce_least_privilege(
        self,
        iam_policy: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Reduce IAM policy to minimum required permissions.

        Args:
            iam_policy: IAM policy document

        Returns:
            Optimized IAM policy with least privilege
        """
        # This is a simplified implementation
        # In production, this would use more sophisticated analysis

        optimized_policy = iam_policy.copy()
        statements = optimized_policy.get("statements", [])

        for statement in statements:
            # Remove wildcard actions
            actions = statement.get("actions", [])
            if "*" in actions:
                # Replace with specific actions (example)
                statement["actions"] = [
                    "ec2:DescribeInstances",
                    "ec2:StartInstances",
                    "ec2:StopInstances"
                ]

            # Remove wildcard resources
            resources = statement.get("resources", [])
            if "*" in resources:
                # Replace with specific resource ARNs (example)
                statement["resources"] = [
                    "arn:aws:ec2:*:*:instance/*"
                ]

        return optimized_policy

    def validate_iam_policy(self, policy: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate a single IAM policy for security violations.
        
        Args:
            policy: IAM policy document
            
        Returns:
            Validation result with violations and decision
        """
        from backend.security.security_audit_logger import SecurityDecision
        
        violations = []
        
        # Check for wildcard actions
        for statement in policy.get("Statement", []):
            actions = statement.get("Action", [])
            if isinstance(actions, str):
                actions = [actions]
            
            for action in actions:
                if "*" in action:
                    violations.append(f"Policy uses wildcard action: {action}")
            
            # Check for wildcard resources
            resources = statement.get("Resource", [])
            if isinstance(resources, str):
                resources = [resources]
            
            for resource in resources:
                if resource == "*":
                    violations.append("Policy uses wildcard resource: *")
        
        is_valid = len(violations) == 0
        decision = SecurityDecision.APPROVED if is_valid else SecurityDecision.DENIED
        
        # Log to audit logger if available
        if self.audit_logger:
            self.audit_logger.log_iam_policy_validation(
                policy=policy,
                decision=decision,
                reasoning="IAM policy validation" if is_valid else "IAM policy has violations",
                violations=violations if violations else None
            )
        
        return {
            "is_valid": is_valid,
            "violations": violations,
            "decision": decision
        }
    
    def validate_security_group(self, security_group: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate a single security group for security violations.
        
        Args:
            security_group: Security group configuration
            
        Returns:
            Validation result with violations and decision
        """
        from backend.security.security_audit_logger import SecurityDecision
        
        violations = []
        
        # Check for overly permissive rules
        for permission in security_group.get("IpPermissions", []):
            from_port = permission.get("FromPort")
            to_port = permission.get("ToPort")
            
            # Check if open to world on sensitive ports
            for ip_range in permission.get("IpRanges", []):
                cidr = ip_range.get("CidrIp")
                if cidr == "0.0.0.0/0":
                    # Sensitive ports that should not be open to world
                    sensitive_ports = [22, 3389, 3306, 5432, 5984, 6379, 27017]
                    if from_port in sensitive_ports or to_port in sensitive_ports:
                        violations.append(
                            f"Security group allows access from 0.0.0.0/0 on sensitive port {from_port}"
                        )
        
        is_valid = len(violations) == 0
        decision = SecurityDecision.APPROVED if is_valid else SecurityDecision.DENIED
        
        # Log to audit logger if available
        if self.audit_logger:
            self.audit_logger.log_security_group_validation(
                security_group=security_group,
                decision=decision,
                reasoning="Security group validation" if is_valid else "Security group has violations",
                violations=violations if violations else None
            )
        
        return {
            "is_valid": is_valid,
            "violations": violations,
            "decision": decision
        }
    
    def validate_deployment_security(self, deployment_spec: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate entire deployment for security violations.
        
        Args:
            deployment_spec: Deployment specification with IAM policies and security groups
            
        Returns:
            Validation result with violations and decision
        """
        from backend.security.security_audit_logger import SecurityDecision
        
        all_violations = []
        
        # Validate all IAM policies
        for policy in deployment_spec.get("iam_policies", []):
            result = self.validate_iam_policy(policy)
            if not result["is_valid"]:
                all_violations.extend(result["violations"])
        
        # Validate all security groups
        for sg in deployment_spec.get("security_groups", []):
            result = self.validate_security_group(sg)
            if not result["is_valid"]:
                all_violations.extend(result["violations"])
        
        is_valid = len(all_violations) == 0
        decision = SecurityDecision.APPROVED if is_valid else SecurityDecision.DENIED
        
        # Log deployment validation if audit logger available
        if self.audit_logger and not is_valid:
            self.audit_logger.log_deployment_blocked(
                reasoning="Deployment has security violations",
                violations=all_violations,
                context={"deployment_spec": deployment_spec}
            )
        
        return {
            "is_valid": is_valid,
            "violations": all_violations,
            "decision": decision
        }
