"""
Cost Tracking Service - Tracks AWS costs per user and per application.

Uses AWS Cost Explorer API to fetch costs, tags resources for cost allocation,
and stores cost data in Firestore for the billing dashboard.
"""

import asyncio
import boto3
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from botocore.exceptions import ClientError

from aws.session_manager import SessionManager, get_session_manager

_ACCOUNT_COST_CACHE_TTL_SECONDS = 300
_account_cost_cache: dict[str, tuple[datetime, Dict]] = {}
_account_cost_inflight: dict[str, asyncio.Task[Dict]] = {}
_account_cost_semaphore = asyncio.Semaphore(2)


class CostTrackingService:
    """
    Tracks and reports AWS costs per tenant and application.
    
    Features:
    - Fetch costs from AWS Cost Explorer by account
    - Group costs by cost allocation tags (opsynth:app_id, opsynth:user_id)
    - Calculate per-application cost breakdown
    - Store monthly cost summaries in Firestore
    - Project monthly costs from current usage
    - Support cost alerts and budget tracking
    """
    
    def __init__(self, firestore_db=None, aws_account_id: str = None):
        """
        Initialize cost tracking service.
        
        Args:
            firestore_db: Optional Firestore database instance
            aws_account_id: Optional AWS account ID to assume role into
        """
        self.firestore_db = firestore_db
        self.session_manager = get_session_manager()
        
        # If an aws_account_id is provided, try to assume role into that account
        # to access Cost Explorer. In an AWS Organization, the management account
        # can see all linked account costs without assuming role.
        try:
            if aws_account_id:
                session = self.session_manager.get_session(
                    account_id=aws_account_id,
                    session_name="cost-tracking",
                )
                self.ce_client = session.client('ce')
            else:
                self.ce_client = boto3.client('ce')
        except Exception as e:
            print(f"⚠ Could not create Cost Explorer client: {e}")
            self.ce_client = boto3.client('ce')  # Fallback to default

    
    async def get_account_costs(
        self,
        aws_account_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        granularity: str = "DAILY"
    ) -> Dict:
        """
        Get costs for a specific AWS account.
        
        Args:
            aws_account_id: AWS account ID
            start_date: Start date (YYYY-MM-DD), defaults to first of current month
            end_date: End date (YYYY-MM-DD), defaults to today
            granularity: DAILY, MONTHLY, or HOURLY
            
        Returns:
            Cost breakdown with total, by-service, and by-day data
        """
        start_date, display_end_date, query_end_date = self._resolve_time_period(
            start_date,
            end_date,
        )

        cache_key = "|".join([aws_account_id, start_date, display_end_date, granularity])
        cached = _account_cost_cache.get(cache_key)
        now = datetime.utcnow()
        if cached and (now - cached[0]).total_seconds() < _ACCOUNT_COST_CACHE_TTL_SECONDS:
            return cached[1]

        if cached:
            self._ensure_account_cost_refresh(
                cache_key=cache_key,
                aws_account_id=aws_account_id,
                start_date=start_date,
                display_end_date=display_end_date,
                query_end_date=query_end_date,
                granularity=granularity,
            )
            return cached[1]

        task = _account_cost_inflight.get(cache_key)
        if task:
            return await asyncio.shield(task)

        task = asyncio.create_task(
            self._refresh_account_costs(
                cache_key=cache_key,
                aws_account_id=aws_account_id,
                start_date=start_date,
                display_end_date=display_end_date,
                query_end_date=query_end_date,
                granularity=granularity,
            )
        )
        _account_cost_inflight[cache_key] = task
        try:
            return await asyncio.shield(task)
        finally:
            _account_cost_inflight.pop(cache_key, None)

    def _ensure_account_cost_refresh(
        self,
        *,
        cache_key: str,
        aws_account_id: str,
        start_date: str,
        display_end_date: str,
        query_end_date: str,
        granularity: str,
    ) -> None:
        if cache_key in _account_cost_inflight:
            return
        task = asyncio.create_task(
            self._refresh_account_costs(
                cache_key=cache_key,
                aws_account_id=aws_account_id,
                start_date=start_date,
                display_end_date=display_end_date,
                query_end_date=query_end_date,
                granularity=granularity,
            )
        )
        _account_cost_inflight[cache_key] = task

        def _cleanup(done_task: asyncio.Task[Dict]) -> None:
            _account_cost_inflight.pop(cache_key, None)
            try:
                done_task.result()
            except Exception:
                pass

        task.add_done_callback(_cleanup)

    async def _refresh_account_costs(
        self,
        *,
        cache_key: str,
        aws_account_id: str,
        start_date: str,
        display_end_date: str,
        query_end_date: str,
        granularity: str,
    ) -> Dict:
        async with _account_cost_semaphore:
            payload = await asyncio.to_thread(
                self._get_account_costs_sync,
                aws_account_id,
                start_date,
                display_end_date,
                query_end_date,
                granularity,
            )
        _account_cost_cache[cache_key] = (datetime.utcnow(), payload)
        return payload

    def _account_is_linked(self, aws_account_id: str) -> bool:
        """Return True if this account is a member of an AWS Organization."""
        try:
            org = boto3.client('organizations')
            org.describe_account(AccountId=aws_account_id)
            return True
        except Exception:
            return False

    def _get_account_costs_sync(
        self,
        aws_account_id: str,
        start_date: str,
        display_end_date: str,
        query_end_date: str,
        granularity: str,
    ) -> Dict:
        try:
            # Only apply LINKED_ACCOUNT filter for Organization member accounts.
            # Standalone accounts should query without the filter.
            is_linked = self._account_is_linked(aws_account_id)
            kwargs = {
                'TimePeriod': {
                    'Start': start_date,
                    'End': query_end_date
                },
                'Granularity': granularity,
                'Metrics': ['BlendedCost', 'UnblendedCost', 'UsageQuantity'],
                'GroupBy': [
                    {'Type': 'DIMENSION', 'Key': 'SERVICE'}
                ],
            }
            if is_linked:
                kwargs['Filter'] = {
                    'Dimensions': {
                        'Key': 'LINKED_ACCOUNT',
                        'Values': [aws_account_id]
                    }
                }

            response = self.ce_client.get_cost_and_usage(**kwargs)
            
            # Parse results
            total_cost = 0.0
            service_costs = {}
            daily_costs = []
            
            for result in response.get('ResultsByTime', []):
                period_start = result['TimePeriod']['Start']
                period_total = 0.0
                
                for group in result.get('Groups', []):
                    service_name = group['Keys'][0]
                    amount = float(group['Metrics']['BlendedCost']['Amount'])
                    
                    service_costs[service_name] = service_costs.get(service_name, 0.0) + amount
                    period_total += amount
                    total_cost += amount
                
                daily_costs.append({
                    "date": period_start,
                    "cost": round(period_total, 2)
                })
            
            # Sort services by cost (highest first)
            sorted_services = dict(
                sorted(service_costs.items(), key=lambda x: x[1], reverse=True)
            )
            
            # Round values
            rounded_services = {k: round(v, 2) for k, v in sorted_services.items()}
            
            return {
                "account_id": aws_account_id,
                "period": {
                    "start": start_date,
                    "end": display_end_date
                },
                "total_cost": round(total_cost, 2),
                "currency": "USD",
                "service_breakdown": rounded_services,
                "daily_costs": daily_costs,
                "projected_monthly": self._project_monthly_cost(total_cost, start_date, display_end_date),
            }
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error']['Message']
            if error_code == 'AccessDeniedException':
                print(f"Cost Explorer access denied for account {aws_account_id}: {error_message}")
            else:
                print(f"Cost Explorer unavailable for account {aws_account_id}: {error_code} - {error_message}")

            return self._get_unavailable_costs(
                aws_account_id=aws_account_id,
                start_date=start_date,
                end_date=display_end_date,
                error_code=error_code,
                error_message=error_message,
            )
    
    async def get_app_costs(
        self,
        aws_account_id: str,
        app_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict:
        """
        Get costs for a specific application using cost allocation tags.
        
        Args:
            aws_account_id: AWS account ID  
            app_id: Application ID
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            
        Returns:
            Application-specific cost breakdown
        """
        start_date, _, query_end_date = self._resolve_time_period(start_date, end_date)
        
        try:
            response = await asyncio.to_thread(
                self.ce_client.get_cost_and_usage,
                TimePeriod={
                    'Start': start_date,
                    'End': query_end_date
                },
                Granularity='MONTHLY',
                Metrics=['BlendedCost'],
                GroupBy=[
                    {'Type': 'DIMENSION', 'Key': 'SERVICE'}
                ],
                Filter={
                    'And': [
                        {
                            'Dimensions': {
                                'Key': 'LINKED_ACCOUNT',
                                'Values': [aws_account_id]
                            }
                        },
                        {
                            'Tags': {
                                'Key': 'opsynth:app_id',
                                'Values': [app_id]
                            }
                        }
                    ]
                }
            )
            
            total_cost = 0.0
            service_costs = {}
            
            for result in response.get('ResultsByTime', []):
                for group in result.get('Groups', []):
                    service_name = group['Keys'][0]
                    amount = float(group['Metrics']['BlendedCost']['Amount'])
                    service_costs[service_name] = service_costs.get(service_name, 0.0) + amount
                    total_cost += amount
            
            return {
                "app_id": app_id,
                "total_cost": round(total_cost, 2),
                "service_breakdown": {k: round(v, 2) for k, v in service_costs.items()},
            }
            
        except ClientError:
            # Return mock data if tag-based filtering not available
            return {
                "app_id": app_id,
                "total_cost": 0.0,
                "service_breakdown": {},
            }
    
    async def get_costs_by_application(
        self,
        aws_account_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict]:
        """
        Get costs grouped by application (using opsynth:app_id tag).
        
        Returns:
            List of application cost summaries
        """
        start_date, _, query_end_date = self._resolve_time_period(start_date, end_date)
        
        try:
            response = await asyncio.to_thread(
                self.ce_client.get_cost_and_usage,
                TimePeriod={
                    'Start': start_date,
                    'End': query_end_date
                },
                Granularity='MONTHLY',
                Metrics=['BlendedCost'],
                GroupBy=[
                    {'Type': 'TAG', 'Key': 'opsynth:app_id'}
                ],
                Filter={
                    'Dimensions': {
                        'Key': 'LINKED_ACCOUNT',
                        'Values': [aws_account_id]
                    }
                }
            )
            
            app_costs = []
            for result in response.get('ResultsByTime', []):
                for group in result.get('Groups', []):
                    tag_value = group['Keys'][0]
                    # Tag format is "opsynth:app_id$value" or just the value
                    # Split only on first '$' so app_ids containing '$' survive
                    app_id = tag_value.split('$', 1)[-1] if '$' in tag_value else tag_value
                    
                    if not app_id or app_id == '':
                        continue
                    
                    amount = float(group['Metrics']['BlendedCost']['Amount'])
                    app_costs.append({
                        "app_id": app_id,
                        "cost": round(amount, 2)
                    })
            
            # Sort by cost descending
            app_costs.sort(key=lambda x: x["cost"], reverse=True)
            
            return app_costs
            
        except ClientError:
            return []
    
    async def store_monthly_costs(
        self,
        user_id: str,
        aws_account_id: str
    ) -> Dict:
        """
        Fetch current month costs and store in Firestore.
        Called by a daily cron job.
        
        Args:
            user_id: User ID  
            aws_account_id: AWS account ID
            
        Returns:
            Stored cost summary
        """
        if not self.firestore_db:
            return {"error": "Firestore not configured"}
        
        now = datetime.utcnow()
        month_key = now.strftime("%Y-%m")
        
        # Get account costs
        account_costs = await self.get_account_costs(aws_account_id)
        
        # Get per-app costs
        app_costs = await self.get_costs_by_application(aws_account_id)
        
        # Build cost summary
        cost_summary = {
            "user_id": user_id,
            "aws_account_id": aws_account_id,
            "month": month_key,
            "total_cost": account_costs.get("total_cost", 0.0),
            "projected_monthly": account_costs.get("projected_monthly", 0.0),
            "currency": "USD",
            "service_breakdown": account_costs.get("service_breakdown", {}),
            "app_costs": {app["app_id"]: app["cost"] for app in app_costs},
            "daily_costs": account_costs.get("daily_costs", []),
            "updated_at": datetime.utcnow().isoformat(),
        }
        
        # Store in Firestore: costs/{user_id}/monthly/{YYYY-MM}
        self.firestore_db.collection("costs").document(user_id) \
            .collection("monthly").document(month_key) \
            .set(cost_summary, merge=True)
        
        return cost_summary
    
    async def get_historical_costs(
        self,
        user_id: str,
        months: int = 6
    ) -> List[Dict]:
        """
        Get historical monthly cost data from Firestore.
        
        Args:
            user_id: User ID
            months: Number of months of history to retrieve
            
        Returns:
            List of monthly cost summaries
        """
        if not self.firestore_db:
            return []
        
        now = datetime.utcnow()
        results = []
        
        for i in range(months):
            month_date = now - timedelta(days=30 * i)
            month_key = month_date.strftime("%Y-%m")
            
            doc = self.firestore_db.collection("costs").document(user_id) \
                .collection("monthly").document(month_key).get()
            
            if doc.exists:
                results.append(doc.to_dict())
            else:
                results.append({
                    "month": month_key,
                    "total_cost": 0.0,
                    "projected_monthly": 0.0,
                })
        
        return results
    
    async def check_budget_alerts(
        self,
        user_id: str,
        aws_account_id: str
    ) -> Dict:
        """
        Check if current costs exceed budget thresholds.
        
        Returns alert status and recommendations.
        """
        if not self.firestore_db:
            return {"alerts": []}
        
        # Get user's budget settings
        settings_doc = self.firestore_db.collection("users").document(user_id).get()
        if not settings_doc.exists:
            return {"alerts": []}
        
        user_data = settings_doc.to_dict()
        monthly_budget = user_data.get("monthly_budget", 100.0)
        
        # Get current month costs
        account_costs = await self.get_account_costs(aws_account_id)
        current_cost = account_costs.get("total_cost", 0.0)
        projected_cost = account_costs.get("projected_monthly", 0.0)
        
        alerts = []
        
        # Check 80% threshold
        if current_cost >= monthly_budget * 0.8:
            alerts.append({
                "type": "warning",
                "threshold": "80%",
                "message": f"You've used {(current_cost/monthly_budget)*100:.0f}% of your ${monthly_budget:.2f} monthly budget",
                "current_cost": current_cost,
                "budget": monthly_budget,
            })
        
        # Check 100% threshold
        if current_cost >= monthly_budget:
            alerts.append({
                "type": "critical",
                "threshold": "100%",
                "message": f"You've exceeded your ${monthly_budget:.2f} monthly budget (current: ${current_cost:.2f})",
                "current_cost": current_cost,
                "budget": monthly_budget,
            })
        
        # Check projected overage
        if projected_cost > monthly_budget and current_cost < monthly_budget:
            alerts.append({
                "type": "info",
                "threshold": "projected",
                "message": f"Projected monthly cost (${projected_cost:.2f}) exceeds your ${monthly_budget:.2f} budget",
                "projected_cost": projected_cost,
                "budget": monthly_budget,
            })
        
        return {
            "current_cost": current_cost,
            "projected_cost": projected_cost,
            "budget": monthly_budget,
            "alerts": alerts,
        }
    
    def _project_monthly_cost(
        self,
        current_cost: float,
        start_date: str,
        end_date: str
    ) -> float:
        """
        Project the full monthly cost based on current spending.
        
        Uses simple linear projection: 
        projected = current_cost * (days_in_month / days_elapsed)
        """
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            
            # `end_date` is the last included day in the window.
            days_elapsed = max((end - start).days + 1, 1)
            
            # Get days in month
            if start.month == 12:
                days_in_month = (datetime(start.year + 1, 1, 1) - datetime(start.year, 12, 1)).days
            else:
                days_in_month = (datetime(start.year, start.month + 1, 1) - datetime(start.year, start.month, 1)).days
            
            projected = current_cost * (days_in_month / days_elapsed)
            return round(projected, 2)
        except Exception:
            return round(current_cost * 1.1, 2)  # Fallback: 10% more than current

    def _resolve_time_period(
        self,
        start_date: Optional[str],
        end_date: Optional[str],
    ) -> tuple[str, str, str]:
        """Return start date, inclusive display end, and exclusive CE end."""
        now = datetime.utcnow().date()
        start = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else now.replace(day=1)
        end_inclusive = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else now

        if end_inclusive < start:
            end_inclusive = start

        end_exclusive = end_inclusive + timedelta(days=1)

        return (
            start.strftime("%Y-%m-%d"),
            end_inclusive.strftime("%Y-%m-%d"),
            end_exclusive.strftime("%Y-%m-%d"),
        )
    
    def _get_mock_costs(
        self,
        aws_account_id: str,
        start_date: str,
        end_date: str
    ) -> Dict:
        """Return mock cost data for development/testing."""
        now = datetime.utcnow()
        
        return {
            "account_id": aws_account_id,
            "period": {
                "start": start_date,
                "end": end_date
            },
            "total_cost": 45.67,
            "currency": "USD",
            "service_breakdown": {
                "Amazon Elastic Compute Cloud": 20.00,
                "Amazon Relational Database Service": 15.00,
                "Amazon Simple Storage Service": 5.00,
                "Amazon CloudFront": 3.50,
                "Amazon CloudWatch": 2.17,
            },
            "daily_costs": [
                {"date": (now - timedelta(days=i)).strftime("%Y-%m-%d"), "cost": round(1.5 + (i % 3) * 0.5, 2)}
                for i in range(min(30, (datetime.strptime(end_date, "%Y-%m-%d") - datetime.strptime(start_date, "%Y-%m-%d")).days + 1))
            ],
            "projected_monthly": 52.00,
            "mock": True,
        }

    def _get_unavailable_costs(
        self,
        aws_account_id: str,
        start_date: str,
        end_date: str,
        error_code: str,
        error_message: str,
    ) -> Dict:
        """Return an explicit empty state when Cost Explorer is unavailable."""
        status = "access_denied" if error_code == "AccessDeniedException" else "unavailable"
        message = (
            "Billing data is unavailable because this AWS identity does not have Cost Explorer access."
            if status == "access_denied"
            else "Billing data is temporarily unavailable from AWS Cost Explorer."
        )

        return {
            "account_id": aws_account_id,
            "period": {
                "start": start_date,
                "end": end_date
            },
            "total_cost": 0.0,
            "currency": "USD",
            "service_breakdown": {},
            "daily_costs": [],
            "projected_monthly": 0.0,
            "billing_status": status,
            "message": message,
            "error_code": error_code,
            "error_detail": error_message,
        }
