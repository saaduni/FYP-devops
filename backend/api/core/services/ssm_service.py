"""
SSM Parameter Store Service for Environment Variables.

Stores application env vars in AWS SSM Parameter Store under a hierarchical path:
    /opsynth/{app_id}/{KEY}

ECS task definitions reference these via the `secrets` field (valueFrom),
which means ECS pulls fresh values from SSM at task startup.
"""

import boto3
from typing import List, Dict, Optional


class SSMService:
    """Manages environment variables in AWS SSM Parameter Store."""

    # Path prefix for all OpSynth app env vars
    PATH_PREFIX = "/opsynth"

    def __init__(self, session: boto3.Session = None):
        self.session = session or boto3.Session()
        self.ssm = self.session.client("ssm")
        self.region = self.session.region_name or "us-east-1"
        self.account_id = self.session.client("sts").get_caller_identity()["Account"]

    def _param_path(self, app_id: str) -> str:
        """Return the SSM path prefix for an app's env vars."""
        return f"{self.PATH_PREFIX}/{app_id}"

    def _param_name(self, app_id: str, key: str) -> str:
        """Return the full SSM parameter name for a single env var."""
        return f"{self.PATH_PREFIX}/{app_id}/{key}"

    def _param_arn(self, app_id: str, key: str) -> str:
        """Return the full ARN for an SSM parameter."""
        return f"arn:aws:ssm:{self.region}:{self.account_id}:parameter{self.PATH_PREFIX}/{app_id}/{key}"

    async def sync_env_vars(
        self,
        app_id: str,
        variables: List[Dict[str, str]],
    ) -> Dict[str, str]:
        """
        Sync all env vars to SSM Parameter Store.

        - Creates or updates each variable as a parameter.
        - Deletes parameters that no longer exist.
        - Non-secrets use String type, secrets use SecureString.

        Args:
            app_id: Application ID
            variables: List of {"key": "...", "value": "...", "is_secret": bool}

        Returns:
            Dict mapping env var key → SSM parameter ARN
        """
        path_prefix = self._param_path(app_id)
        arns = {}

        # 1. Put all current env vars into SSM
        for var in variables:
            key = var.get("key", "")
            value = var.get("value", "")
            is_secret = var.get("is_secret", False)

            if not key:
                continue

            # Skip empty values — SSM requires length >= 1
            # These will be synced later when the user provides a value
            if not value:
                continue

            param_name = self._param_name(app_id, key)
            param_type = "SecureString" if is_secret else "String"

            try:
                # Try creating new parameter (with tags)
                self.ssm.put_parameter(
                    Name=param_name,
                    Value=value,
                    Type=param_type,
                    Tags=[
                        {"Key": "opsynth:app_id", "Value": app_id},
                        {"Key": "opsynth:managed", "Value": "true"},
                    ],
                )
                arns[key] = self._param_arn(app_id, key)
            except self.ssm.exceptions.ParameterAlreadyExists:
                # Parameter exists — update with Overwrite (no tags allowed)
                try:
                    self.ssm.put_parameter(
                        Name=param_name,
                        Value=value,
                        Type=param_type,
                        Overwrite=True,
                    )
                    arns[key] = self._param_arn(app_id, key)
                except Exception as e:
                    print(f"⚠ SSM update failed for {key}: {e}")
            except Exception as e:
                print(f"⚠ SSM put_parameter failed for {key}: {e}")

        # 2. Delete any old parameters that are no longer in the variable list
        current_keys = {var.get("key") for var in variables if var.get("key")}
        try:
            existing = self.ssm.get_parameters_by_path(
                Path=path_prefix + "/",
                Recursive=False,
                MaxResults=50,
            )
            for param in existing.get("Parameters", []):
                # Extract key name from path: /opsynth/{app_id}/{KEY} → KEY
                param_key = param["Name"].split("/")[-1]
                if param_key not in current_keys:
                    try:
                        self.ssm.delete_parameter(Name=param["Name"])
                        print(f"  → Deleted stale SSM param: {param_key}")
                    except Exception:
                        pass
        except Exception:
            pass  # If we can't list, skip cleanup

        return arns

    def get_env_var_arns(self, app_id: str, keys: List[str]) -> Dict[str, str]:
        """
        Get SSM parameter ARNs for a list of env var keys.
        Used by ECS task definition to reference env vars.

        Returns:
            Dict mapping env var key → SSM parameter ARN
        """
        return {key: self._param_arn(app_id, key) for key in keys}

    async def delete_app_params(self, app_id: str):
        """Delete all SSM parameters for an application."""
        path_prefix = self._param_path(app_id)
        try:
            existing = self.ssm.get_parameters_by_path(
                Path=path_prefix + "/",
                Recursive=True,
                MaxResults=50,
            )
            names = [p["Name"] for p in existing.get("Parameters", [])]
            if names:
                # delete_parameters accepts max 10 at a time
                for i in range(0, len(names), 10):
                    batch = names[i:i+10]
                    self.ssm.delete_parameters(Names=batch)
                print(f"✓ Deleted {len(names)} SSM parameters for app {app_id}")
        except Exception as e:
            print(f"⚠ Could not clean up SSM parameters: {e}")
