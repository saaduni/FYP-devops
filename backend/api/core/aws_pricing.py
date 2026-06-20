"""Re-export from top-level core.aws_pricing so imports work inside backend/api/."""

import importlib.util
import os

_top_level_path = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "core", "aws_pricing.py")
)
_spec = importlib.util.spec_from_file_location("core.aws_pricing", _top_level_path)
_aws_pricing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_aws_pricing)

get_pricing = _aws_pricing.get_pricing
AWSPricing = _aws_pricing.AWSPricing
