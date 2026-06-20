"""
Deployment Policy Service — Determines deployment UX based on repo mode.

Decision matrix:
  fullstack_coupled  → component selector with "Deploy Both" option (no technical level branching)
  monorepo_multi_app → existing component selector behavior
  single_app         → single flow (no changes)
  ambiguous          → fallback to component selector with options

This service is deterministic: same inputs always produce the same policy decision.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from .repo_classifier import RepoMode, ClassificationResult, DetectedComponent, ComponentType


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

class TechnicalLevel(str, Enum):
    TECHNICAL = "technical"
    NON_TECHNICAL = "non_technical"


class DeploymentPolicyDecision(str, Enum):
    """What the UX should do based on policy."""
    AUTO_FULLSTACK = "auto_fullstack"           # Non-technical: friendly confirm dialog
    CHOOSE_MODE = "choose_mode"                  # Technical: show full-stack vs individual choice
    SELECT_COMPONENT = "select_component"         # Monorepo: show component selector
    SINGLE_FLOW = "single_flow"                  # Single app: standard deploy flow
    MANUAL_GUIDANCE = "manual_guidance"          # Ambiguous: show guidance with options


class DeploymentMode(str, Enum):
    """How the deployment will be executed."""
    FULLSTACK_BUNDLE = "fullstack_bundle"
    SINGLE = "single"
    COMPONENT = "component"


class DeployOption:
    """A deployment option presented to the user."""

    def __init__(
        self,
        mode: DeploymentMode,
        label: str,
        description: str,
        component_ids: Optional[List[str]] = None,
        is_recommended: bool = False,
    ):
        self.mode = mode
        self.label = label
        self.description = description
        self.component_ids = component_ids or []
        self.is_recommended = is_recommended

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode.value,
            "label": self.label,
            "description": self.description,
            "componentIds": self.component_ids,
            "isRecommended": self.is_recommended,
        }


class PolicyResult:
    """Complete policy decision for a given app + user."""

    def __init__(
        self,
        decision: DeploymentPolicyDecision,
        repo_mode: RepoMode,
        components: List[DetectedComponent],
        options: List[DeployOption],
        requires_choice: bool,
        friendly_message: Optional[str] = None,
        recommended_mode: Optional[DeploymentMode] = None,
    ):
        self.decision = decision
        self.repo_mode = repo_mode
        self.components = components
        self.options = options
        self.requires_choice = requires_choice
        self.friendly_message = friendly_message
        self.recommended_mode = recommended_mode

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision.value,
            "repo_mode": self.repo_mode.value,
            "components": [c.to_dict() for c in self.components],
            "options": [o.to_dict() for o in self.options],
            "requiresChoice": self.requires_choice,
            "friendlyMessage": self.friendly_message,
            "recommendedMode": self.recommended_mode.value if self.recommended_mode else None,
        }


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class DeploymentPolicyService:
    """
    Determines deployment UX based on repository classification and user technical level.
    """

    @staticmethod
    def resolve(
        classification: ClassificationResult,
        technical_level: str = "non_technical",
        project_override: Optional[str] = None,
    ) -> PolicyResult:
        """
        Resolve deployment policy from classification + user preferences.

        Args:
            classification: Result from RepoClassifier
            technical_level: "technical" or "non_technical" (from user profile)
            project_override: Optional per-project override for deployment mode

        Returns:
            PolicyResult with decision, options, and UX guidance
        """
        # Normalize technical level
        try:
            tech_level = TechnicalLevel(technical_level)
        except ValueError:
            tech_level = TechnicalLevel.NON_TECHNICAL

        # Apply project-level override if set
        if project_override:
            return DeploymentPolicyService._apply_override(classification, project_override, tech_level)

        repo_mode = classification.repo_mode
        components = classification.components

        # ── Decision Matrix ──────────────────────────────────────────────

        if repo_mode == RepoMode.FULLSTACK_COUPLED:
            return DeploymentPolicyService._resolve_fullstack_coupled(components, tech_level)

        if repo_mode == RepoMode.MONOREPO_MULTI_APP:
            return DeploymentPolicyService._resolve_monorepo(components)

        if repo_mode == RepoMode.SINGLE_APP:
            return DeploymentPolicyService._resolve_single_app(components)

        # RepoMode.AMBIGUOUS
        return DeploymentPolicyService._resolve_ambiguous(components, tech_level)

    # ── Private resolvers ────────────────────────────────────────────────

    @staticmethod
    def _resolve_fullstack_coupled(
        components: List[DetectedComponent],
        tech_level: TechnicalLevel,
    ) -> PolicyResult:
        """Resolve policy for fullstack coupled repos.

        Always shows a component selector with individual components + "Deploy Both" option.
        No technical level branching — smooth UX for all users.
        """
        all_component_ids = [c.component_id for c in components]

        return PolicyResult(
            decision=DeploymentPolicyDecision.SELECT_COMPONENT,
            repo_mode=RepoMode.FULLSTACK_COUPLED,
            components=components,
            options=[
                DeployOption(
                    mode=DeploymentMode.FULLSTACK_BUNDLE,
                    label="Deploy Both",
                    description="Deploy frontend and backend together with automatic environment linking (CORS, API URLs).",
                    component_ids=all_component_ids,
                    is_recommended=True,
                ),
                DeployOption(
                    mode=DeploymentMode.COMPONENT,
                    label="Select Component",
                    description="Deploy frontend or backend separately.",
                    component_ids=all_component_ids,
                ),
            ],
            requires_choice=True,
            friendly_message=(
                "This repository has a frontend and backend. "
                "You can deploy both together (recommended) or choose a specific component."
            ),
            recommended_mode=DeploymentMode.FULLSTACK_BUNDLE,
        )

    @staticmethod
    def _resolve_monorepo(components: List[DetectedComponent]) -> PolicyResult:
        """Resolve policy for monorepo multi-app repos."""
        return PolicyResult(
            decision=DeploymentPolicyDecision.SELECT_COMPONENT,
            repo_mode=RepoMode.MONOREPO_MULTI_APP,
            components=components,
            options=[
                DeployOption(
                    mode=DeploymentMode.COMPONENT,
                    label="Select Component",
                    description="Choose which component to deploy from this monorepo.",
                    component_ids=[c.component_id for c in components],
                ),
            ],
            requires_choice=True,
            friendly_message=(
                "This repository contains multiple independent applications. "
                "Select which one you'd like to deploy."
            ),
        )

    @staticmethod
    def _resolve_single_app(components: List[DetectedComponent]) -> PolicyResult:
        """Resolve policy for single-app repos."""
        component_ids = [c.component_id for c in components]
        return PolicyResult(
            decision=DeploymentPolicyDecision.SINGLE_FLOW,
            repo_mode=RepoMode.SINGLE_APP,
            components=components,
            options=[
                DeployOption(
                    mode=DeploymentMode.SINGLE,
                    label="Deploy Application",
                    description="Deploy this application to AWS.",
                    component_ids=component_ids,
                    is_recommended=True,
                ),
            ],
            requires_choice=False,
            recommended_mode=DeploymentMode.SINGLE,
        )

    @staticmethod
    def _resolve_ambiguous(
        components: List[DetectedComponent],
        tech_level: TechnicalLevel,
    ) -> PolicyResult:
        """Resolve policy for ambiguous repos — show component selector with options."""
        all_ids = [c.component_id for c in components] if components else ["root"]
        has_fe_be = (
            len(components) >= 2
            and any(c.component_type == ComponentType.FRONTEND for c in components)
            and any(c.component_type == ComponentType.BACKEND for c in components)
        )

        options = []
        if has_fe_be:
            options.append(DeployOption(
                mode=DeploymentMode.FULLSTACK_BUNDLE,
                label="Deploy Both",
                description="Deploy frontend and backend together with auto env linking.",
                component_ids=all_ids,
                is_recommended=True,
            ))
        options.append(DeployOption(
            mode=DeploymentMode.SINGLE,
            label="Deploy as Single App",
            description="Deploy the entire repo as one application.",
            component_ids=["root"],
            is_recommended=not has_fe_be,
        ))
        if components:
            options.append(DeployOption(
                mode=DeploymentMode.COMPONENT,
                label="Select Component",
                description="Deploy a specific component separately.",
                component_ids=all_ids,
            ))

        return PolicyResult(
            decision=DeploymentPolicyDecision.SELECT_COMPONENT,
            repo_mode=RepoMode.AMBIGUOUS,
            components=components,
            options=options,
            requires_choice=True,
            friendly_message=(
                "Choose how you'd like to deploy this project."
            ),
            recommended_mode=DeploymentMode.FULLSTACK_BUNDLE if has_fe_be else DeploymentMode.SINGLE,
        )

    @staticmethod
    def _apply_override(
        classification: ClassificationResult,
        override: str,
        tech_level: TechnicalLevel,
    ) -> PolicyResult:
        """Apply a per-project deployment mode override."""
        try:
            override_mode = DeploymentMode(override)
        except ValueError:
            # Invalid override, fall back to normal resolution
            return DeploymentPolicyService.resolve(classification, tech_level.value)

        components = classification.components
        all_ids = [c.component_id for c in components]

        if override_mode == DeploymentMode.FULLSTACK_BUNDLE:
            return PolicyResult(
                decision=DeploymentPolicyDecision.AUTO_FULLSTACK,
                repo_mode=classification.repo_mode,
                components=components,
                options=[
                    DeployOption(
                        mode=DeploymentMode.FULLSTACK_BUNDLE,
                        label="Deploy Together",
                        description="Deploy frontend and backend together with auto env linking.",
                        component_ids=all_ids,
                        is_recommended=True,
                    ),
                ],
                requires_choice=False,
                recommended_mode=DeploymentMode.FULLSTACK_BUNDLE,
            )

        if override_mode == DeploymentMode.COMPONENT:
            return PolicyResult(
                decision=DeploymentPolicyDecision.SELECT_COMPONENT,
                repo_mode=classification.repo_mode,
                components=components,
                options=[
                    DeployOption(
                        mode=DeploymentMode.COMPONENT,
                        label="Select Component",
                        description="Choose which component to deploy.",
                        component_ids=all_ids,
                    ),
                ],
                requires_choice=True,
            )

        # SINGLE
        return PolicyResult(
            decision=DeploymentPolicyDecision.SINGLE_FLOW,
            repo_mode=classification.repo_mode,
            components=components,
            options=[
                DeployOption(
                    mode=DeploymentMode.SINGLE,
                    label="Deploy Application",
                    description="Deploy this application.",
                    component_ids=["root"],
                    is_recommended=True,
                ),
            ],
            requires_choice=False,
            recommended_mode=DeploymentMode.SINGLE,
        )
