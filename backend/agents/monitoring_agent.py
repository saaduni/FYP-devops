"""Monitoring Agent for setting up CloudWatch monitoring and alerting."""

import os
from typing import Any, Dict, List, Optional

from services.cloudwatch_alarm_handler import CloudWatchAlarmHandler
from services.notification_service import NotificationChannel


class MonitoringAgent:
    """Sets up CloudWatch monitoring and alerting using AI."""

    def __init__(
        self,
        alarm_handler: Optional[CloudWatchAlarmHandler] = None,
        ai_service=None,
        aws_session=None
    ):
        """
        Initialize monitoring agent.
        
        Args:
            alarm_handler: Handler for CloudWatch alarm notifications
            ai_service: Optional AI service for intelligent monitoring config
            aws_session: Optional boto3 Session for real CloudWatch API calls
        """
        self.alarm_handler = alarm_handler
        self.ai_service = ai_service
        self.aws_session = aws_session

    async def configure(
        self,
        resources: List[Dict[str, Any]],
        user_id: Optional[str] = None,
        notification_channels: Optional[List[NotificationChannel]] = None,
        code_analysis: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Configure CloudWatch alarms and dashboards for resources using AI.

        Returns dict containing:
        - dashboard_url: Direct link to CloudWatch dashboard
        - alarms: List of configured alarm ARNs
        - log_groups: List of log group names

        Args:
            resources: List of provisioned resources
            user_id: Optional user ID for alarm notifications
            notification_channels: Optional list of notification channels
            code_analysis: Optional code analysis for AI context

        Returns:
            Monitoring configuration details
        """
        # Deterministic-by-default monitoring mode.
        # AI can be enabled explicitly via env flag.
        use_ai_monitoring = os.getenv("USE_AI_MONITORING_CONFIG", "false").lower() in ("1", "true", "yes")

        if use_ai_monitoring and self.ai_service and code_analysis:
            try:
                ai_monitoring = await self.ai_service.monitoring_configuration_decision(
                    provisioned_resources=resources,
                    code_analysis=code_analysis
                )
                
                # Create alarms based on AI recommendations
                alarms = []
                for alarm_config in ai_monitoring.get("alarms", []):
                    alarm_arn = self._create_alarm_arn(
                        f"{alarm_config['metric']}-alarm",
                        f"{alarm_config['metric']} {alarm_config.get('comparison', '>')} {alarm_config['threshold']}"
                    )
                    alarms.append(alarm_arn)
                
                # Create dashboard
                dashboard_name = await self._create_dashboard(resources)
                dashboard_url = self._generate_dashboard_url(dashboard_name, "us-east-1")
                
                # Configure log groups
                log_groups = await self._configure_log_groups(resources)
                
                # Configure alarm notifications if handler is available
                if self.alarm_handler and user_id and notification_channels:
                    await self.alarm_handler.configure_alarm_notifications(
                        alarm_arns=alarms,
                        notification_channels=notification_channels,
                        user_id=user_id
                    )
                
                print(f"✓ AI Monitoring: {len(alarms)} alarms, {len(ai_monitoring.get('dashboard_widgets', []))} widgets")
                print(f"  Log retention: {ai_monitoring.get('log_retention_days', 7)} days")
                
                return {
                    "dashboard_url": dashboard_url,
                    "dashboard_name": dashboard_name,
                    "alarms": alarms,
                    "alarm_configs": ai_monitoring.get("alarms", []),
                    "log_groups": log_groups,
                    "log_retention_days": ai_monitoring.get("log_retention_days", 7),
                    "dashboard_widgets": ai_monitoring.get("dashboard_widgets", []),
                    "monitoring_enabled": True,
                    "notification_channels_configured": bool(self.alarm_handler and user_id),
                    "reasoning": ai_monitoring.get("reasoning", "")
                }
                
            except Exception as e:
                print(f"⚠ AI monitoring configuration failed, falling back to rule-based: {e}")
        
        # Fallback to rule-based monitoring
        # Configure alarms for each resource
        alarms = await self._configure_alarms(resources)

        # Create CloudWatch dashboard
        dashboard_name = await self._create_dashboard(resources)
        dashboard_url = self._generate_dashboard_url(dashboard_name, "us-east-1")

        # Configure log groups
        log_groups = await self._configure_log_groups(resources)

        # Configure alarm notifications if handler is available
        if self.alarm_handler and user_id and notification_channels:
            await self.alarm_handler.configure_alarm_notifications(
                alarm_arns=alarms,
                notification_channels=notification_channels,
                user_id=user_id
            )

        return {
            "dashboard_url": dashboard_url,
            "dashboard_name": dashboard_name,
            "alarms": alarms,
            "log_groups": log_groups,
            "monitoring_enabled": True,
            "notification_channels_configured": bool(self.alarm_handler and user_id),
            "reasoning": "Rule-based deterministic monitoring"
        }

    async def _configure_alarms(
        self,
        resources: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Configure CloudWatch alarms for critical metrics.

        Args:
            resources: List of provisioned resources

        Returns:
            List of alarm ARNs
        """
        alarms = []

        for resource in resources:
            resource_type = resource.get("type", "").lower()
            resource_name = resource.get("name", "")

            if resource_type == "ec2":
                # CPU utilization alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-high-cpu",
                        "CPUUtilization > 80%"
                    )
                )
                # Status check alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-status-check",
                        "StatusCheckFailed"
                    )
                )

            elif resource_type == "rds":
                # CPU utilization alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-high-cpu",
                        "CPUUtilization > 80%",
                        metric_name="CPUUtilization",
                        namespace="AWS/RDS"
                    )
                )
                # Storage space alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-low-storage",
                        "FreeStorageSpace < 10GB",
                        metric_name="FreeStorageSpace",
                        namespace="AWS/RDS"
                    )
                )
                # Connection count alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-high-connections",
                        "DatabaseConnections > 80",
                        metric_name="DatabaseConnections",
                        namespace="AWS/RDS"
                    )
                )

            elif resource_type == "lambda":
                # Error rate alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-errors",
                        "Errors > 5%",
                        metric_name="Errors",
                        namespace="AWS/Lambda"
                    )
                )
                # Duration alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-duration",
                        "Duration > 5000ms",
                        metric_name="Duration",
                        namespace="AWS/Lambda"
                    )
                )
                # Throttles alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-throttles",
                        "Throttles > 0",
                        metric_name="Throttles",
                        namespace="AWS/Lambda"
                    )
                )

            elif resource_type in ["alb", "elb"]:
                # Target health alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-unhealthy-targets",
                        "UnHealthyHostCount > 0"
                    )
                )
                # 5xx errors alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-5xx-errors",
                        "HTTPCode_Target_5XX_Count > 10"
                    )
                )

            elif resource_type in ["ecs", "ecs_service", "ecs_task"]:
                # CPU utilization alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-high-cpu",
                        "CPUUtilization > 80%",
                        metric_name="CPUUtilization",
                        namespace="AWS/ECS"
                    )
                )
                # Memory utilization alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-high-memory",
                        "MemoryUtilization > 80%",
                        metric_name="MemoryUtilization",
                        namespace="AWS/ECS"
                    )
                )
                # Running task count alarm
                alarms.append(
                    self._create_alarm_arn(
                        f"{resource_name}-low-running-tasks",
                        "RunningTaskCount < desired",
                        metric_name="RunningTaskCount",
                        namespace="AWS/ECS"
                    )
                )

        return alarms

    def _create_alarm_arn(
        self,
        alarm_name: str,
        condition: str,
        metric_name: str = "CPUUtilization",
        namespace: str = "AWS/EC2",
    ) -> str:
        """
        Create a CloudWatch alarm and return its ARN.

        If aws_session is available, creates a real alarm via boto3.
        Otherwise returns a placeholder ARN.

        Args:
            alarm_name: Name of the alarm
            condition: Alarm condition description
            metric_name: CloudWatch metric name
            namespace: CloudWatch namespace (e.g. AWS/ECS, AWS/EC2, AWS/RDS)

        Returns:
            Alarm ARN
        """
        if self.aws_session:
            try:
                cw = self.aws_session.client('cloudwatch', region_name='us-east-1')
                cw.put_metric_alarm(
                    AlarmName=alarm_name,
                    AlarmDescription=condition,
                    MetricName=metric_name,
                    Namespace=namespace,
                    Statistic='Average',
                    Period=300,
                    EvaluationPeriods=2,
                    Threshold=80.0,
                    ComparisonOperator='GreaterThanThreshold',
                    TreatMissingData='missing',
                )
                account_id = self.aws_session.client('sts').get_caller_identity()['Account']
                return f"arn:aws:cloudwatch:us-east-1:{account_id}:alarm:{alarm_name}"
            except Exception as e:
                print(f"  ⚠ Could not create CloudWatch alarm '{alarm_name}': {e}")
                return f"arn:aws:cloudwatch:us-east-1:000000000000:alarm:{alarm_name}"
        return f"arn:aws:cloudwatch:us-east-1:000000000000:alarm:{alarm_name}"

    async def _create_dashboard(
        self,
        resources: List[Dict[str, Any]]
    ) -> str:
        """
        Create CloudWatch dashboard for deployed resources.

        Args:
            resources: List of provisioned resources

        Returns:
            Dashboard name
        """
        resource_types = set(r.get("type", "") for r in resources)
        dashboard_name = f"devops-ai-{'_'.join(sorted(resource_types))}"

        if self.aws_session:
            try:
                cw = self.aws_session.client('cloudwatch', region_name='us-east-1')
                # Build a simple dashboard with metric widgets for each resource type
                widgets = []
                for rt in sorted(resource_types):
                    metrics = self.get_metrics_for_resource(rt)
                    if metrics:
                        widget = {
                            "type": "metric",
                            "x": 0, "y": len(widgets) * 6, "width": 24, "height": 6,
                            "properties": {
                                "title": f"{rt.upper()} Metrics",
                                "region": "us-east-1",
                                "metrics": [["AWS/{rt}", m] for m in metrics[:4]],
                                "period": 300,
                                "stat": "Average"
                            }
                        }
                        widgets.append(widget)
                if widgets:
                    import json
                    cw.put_dashboard(
                        DashboardName=dashboard_name,
                        DashboardBody=json.dumps({"widgets": widgets})
                    )
                    print(f"✓ CloudWatch dashboard created: {dashboard_name}")
            except Exception as e:
                print(f"  ⚠ Could not create CloudWatch dashboard: {e}")

        return dashboard_name

    def _generate_dashboard_url(
        self,
        dashboard_name: str,
        region: str
    ) -> str:
        """
        Generate CloudWatch dashboard URL.

        Args:
            dashboard_name: Name of the dashboard
            region: AWS region

        Returns:
            Direct link to CloudWatch dashboard in AWS Console
        """
        return (
            f"https://{region}.console.aws.amazon.com/cloudwatch/home"
            f"?region={region}#dashboards:name={dashboard_name}"
        )

    async def _configure_log_groups(
        self,
        resources: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Configure CloudWatch log groups for application logs.

        Args:
            resources: List of provisioned resources

        Returns:
            List of log group names
        """
        log_groups = []

        for resource in resources:
            resource_type = resource.get("type", "").lower()
            resource_name = resource.get("name", "")

            if resource_type == "ec2":
                # Application logs
                log_groups.append(f"/aws/ec2/{resource_name}/application")
                # System logs
                log_groups.append(f"/aws/ec2/{resource_name}/system")

            elif resource_type == "lambda":
                # Lambda automatically creates log groups
                log_groups.append(f"/aws/lambda/{resource_name}")

            elif resource_type == "ecs":
                # ECS task logs
                log_groups.append(f"/aws/ecs/{resource_name}")

        return log_groups

    def get_metrics_for_resource(
        self,
        resource_type: str
    ) -> List[str]:
        """
        Get list of important metrics for a resource type.

        Args:
            resource_type: Type of AWS resource

        Returns:
            List of metric names
        """
        metrics_map = {
            "ec2": [
                "CPUUtilization",
                "NetworkIn",
                "NetworkOut",
                "DiskReadBytes",
                "DiskWriteBytes",
                "StatusCheckFailed"
            ],
            "rds": [
                "CPUUtilization",
                "DatabaseConnections",
                "FreeStorageSpace",
                "ReadLatency",
                "WriteLatency",
                "ReadIOPS",
                "WriteIOPS"
            ],
            "lambda": [
                "Invocations",
                "Errors",
                "Duration",
                "Throttles",
                "ConcurrentExecutions"
            ],
            "alb": [
                "RequestCount",
                "TargetResponseTime",
                "HTTPCode_Target_2XX_Count",
                "HTTPCode_Target_4XX_Count",
                "HTTPCode_Target_5XX_Count",
                "HealthyHostCount",
                "UnHealthyHostCount"
            ],
            "ecs": [
                "CPUUtilization",
                "MemoryUtilization",
                "RunningTaskCount",
                "PendingTaskCount",
                "NetworkRxBytes",
                "NetworkTxBytes"
            ],
            "s3": [
                "BucketSizeBytes",
                "NumberOfObjects",
                "AllRequests",
                "GetRequests",
                "PutRequests",
                "4XXErrors",
                "5XXErrors"
            ],
            "cloudfront": [
                "Requests",
                "BytesDownloaded",
                "BytesUploaded",
                "TotalErrorRate",
                "4xxErrorRate",
                "5xxErrorRate",
                "CacheHitRate"
            ],
            "ecr": [
                "RepositorySizeInBytes",
                "ImageCount"
            ]
        }

        return metrics_map.get(resource_type.lower(), [])
