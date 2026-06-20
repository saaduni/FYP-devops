#!/usr/bin/env python3
"""Best-effort nuclear cleanup for an AWS account."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Callable, Iterable, List, Optional

import boto3
from botocore.exceptions import ClientError


BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "api"))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / "api" / ".env")

from aws.session_manager import get_session_manager


DEFAULT_ACCOUNT_ID = "686458136386"


def log(message: str) -> None:
    print(message, flush=True)


def is_ignored_client_error(error: ClientError, codes: Iterable[str]) -> bool:
    return error.response.get("Error", {}).get("Code") in set(codes)


def call_best_effort(label: str, func: Callable[[], None], dry_run: bool) -> None:
    if dry_run:
        log(f"  [dry-run] {label}")
        return
    try:
        func()
        log(f"  [ok] {label}")
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "ClientError")
        message = exc.response.get("Error", {}).get("Message", str(exc))
        log(f"  [skip] {label} -> {code}: {message}")
    except Exception as exc:
        log(f"  [skip] {label} -> {exc}")


def safe_paginate(client, paginator_name: str, result_key: str, **kwargs) -> List[dict]:
    items: List[dict] = []
    paginator = client.get_paginator(paginator_name)
    for page in paginator.paginate(**kwargs):
        items.extend(page.get(result_key, []))
    return items


def safe_list(client, method_name: str, result_key: str, **kwargs) -> List[dict]:
    response = getattr(client, method_name)(**kwargs)
    return response.get(result_key, [])


def delete_s3(session, dry_run: bool) -> None:
    s3 = session.client("s3")
    log("\n=== S3 Buckets ===")
    for bucket in safe_list(s3, "list_buckets", "Buckets"):
        bucket_name = bucket["Name"]

        def _delete_bucket() -> None:
            try:
                versions = safe_paginate(
                    s3, "list_object_versions", "Versions", Bucket=bucket_name
                )
                delete_markers = safe_paginate(
                    s3, "list_object_versions", "DeleteMarkers", Bucket=bucket_name
                )
                objects = [{"Key": obj["Key"], "VersionId": obj["VersionId"]} for obj in versions]
                objects.extend(
                    {
                        "Key": obj["Key"],
                        "VersionId": obj["VersionId"],
                    }
                    for obj in delete_markers
                )
                if objects:
                    s3.delete_objects(Bucket=bucket_name, Delete={"Objects": objects})
                s3.delete_bucket(Bucket=bucket_name)
            except ClientError as exc:
                if is_ignored_client_error(exc, {"NoSuchBucket"}):
                    return
                raise

        call_best_effort(f"delete S3 bucket {bucket_name}", _delete_bucket, dry_run)


def delete_resource_explorer(session, dry_run: bool) -> None:
    rex = session.client("resource-explorer-2")
    log("\n=== Resource Explorer ===")

    try:
        views = rex.list_views().get("Views", [])
    except ClientError as exc:
        log(f"  [skip] list views -> {exc}")
        views = []

    for view_arn in views:
        call_best_effort(
            f"delete Resource Explorer view {view_arn}",
            lambda view_arn=view_arn: rex.delete_view(ViewArn=view_arn),
            dry_run,
        )

    try:
        indexes = rex.list_indexes().get("Indexes", [])
    except ClientError as exc:
        log(f"  [skip] list indexes -> {exc}")
        indexes = []

    for index in indexes:
        index_arn = index["Arn"]
        region = index.get("Region")
        client = session.client("resource-explorer-2", region_name=region) if region else rex
        call_best_effort(
            f"delete Resource Explorer index {index_arn}",
            lambda client=client, index_arn=index_arn: client.delete_index(Arn=index_arn),
            dry_run,
        )


def delete_athena(session, dry_run: bool) -> None:
    athena_regions = ["us-east-1"]
    log("\n=== Athena ===")
    for region in athena_regions:
        athena = session.client("athena", region_name=region)
        try:
            workgroups = athena.list_work_groups().get("WorkGroups", [])
        except ClientError:
            workgroups = []
        for wg in workgroups:
            name = wg["Name"]
            call_best_effort(
                f"delete Athena workgroup {name} ({region})",
                lambda name=name, athena=athena: athena.delete_work_group(WorkGroup=name, RecursiveDeleteOption=True),
                dry_run,
            )


def delete_apprunner(session, dry_run: bool) -> None:
    apprunner_regions = ["us-east-1"]
    log("\n=== App Runner ===")
    for region in apprunner_regions:
        client = session.client("apprunner", region_name=region)
        try:
            configs = client.list_auto_scaling_configurations().get("AutoScalingConfigurationSummaryList", [])
        except ClientError:
            configs = []
        for cfg in configs:
            arn = cfg["AutoScalingConfigurationArn"]
            call_best_effort(
                f"delete App Runner auto scaling config {arn}",
                lambda arn=arn, client=client: client.delete_auto_scaling_configuration(AutoScalingConfigurationArn=arn),
                dry_run,
            )


def delete_cost_explorer(session, dry_run: bool) -> None:
    ce = session.client("ce")
    log("\n=== Cost Explorer ===")
    try:
        monitors = ce.describe_anomaly_monitors().get("AnomalyMonitors", [])
    except ClientError:
        monitors = []
    for monitor in monitors:
        arn = monitor["MonitorArn"]
        call_best_effort(
            f"delete anomaly monitor {arn}",
            lambda arn=arn: ce.delete_anomaly_monitor(AnomalyMonitorArn=arn),
            dry_run,
        )
    try:
        subs = ce.describe_anomaly_subscriptions().get("AnomalySubscriptions", [])
    except ClientError:
        subs = []
    for sub in subs:
        arn = sub["SubscriptionArn"]
        call_best_effort(
            f"delete anomaly subscription {arn}",
            lambda arn=arn: ce.delete_anomaly_subscription(SubscriptionArn=arn),
            dry_run,
        )


def delete_cloudfront(session, dry_run: bool) -> None:
    cloudfront = session.client("cloudfront")
    log("\n=== CloudFront Distributions ===")
    try:
        response = cloudfront.list_distributions()
    except ClientError as exc:
        log(f"  [skip] CloudFront list failed -> {exc}")
        return

    for dist in response.get("DistributionList", {}).get("Items", []):
        dist_id = dist["Id"]

        def _delete_distribution() -> None:
            config = cloudfront.get_distribution_config(Id=dist_id)
            etag = config["ETag"]
            cfg = config["DistributionConfig"]
            if cfg.get("Enabled", True):
                cfg["Enabled"] = False
                cloudfront.update_distribution(
                    Id=dist_id, IfMatch=etag, DistributionConfig=cfg
                )
                time.sleep(2)
                etag = cloudfront.get_distribution(Id=dist_id)["ETag"]
            cloudfront.delete_distribution(Id=dist_id, IfMatch=etag)

        call_best_effort(f"delete CloudFront distribution {dist_id}", _delete_distribution, dry_run)




def delete_regional_ecs(session, region: str, dry_run: bool) -> None:
    ecs = session.client("ecs", region_name=region)
    log(f"\n=== ECS ({region}) ===")
    for cluster_arn in safe_list(ecs, "list_clusters", "clusterArns"):
        cluster_name = cluster_arn.split("/")[-1]

        def _delete_cluster() -> None:
            for service_arn in safe_list(ecs, "list_services", "serviceArns", cluster=cluster_name):
                service_name = service_arn.split("/")[-1]
                try:
                    ecs.update_service(cluster=cluster_name, service=service_name, desiredCount=0)
                except ClientError:
                    pass
                ecs.delete_service(cluster=cluster_name, service=service_name, force=True)
            for task_def in safe_paginate(ecs, "list_task_definitions", "taskDefinitionArns", status="ACTIVE"):
                ecs.deregister_task_definition(taskDefinition=task_def)
            time.sleep(3)
            ecs.delete_cluster(cluster=cluster_name)

        call_best_effort(f"delete ECS cluster {cluster_name}", _delete_cluster, dry_run)


def delete_regional_ecr(session, region: str, dry_run: bool) -> None:
    ecr = session.client("ecr", region_name=region)
    log(f"\n=== ECR ({region}) ===")
    for repo in safe_list(ecr, "describe_repositories", "repositories"):
        repo_name = repo["repositoryName"]
        call_best_effort(
            f"delete ECR repository {repo_name}",
            lambda repo_name=repo_name: ecr.delete_repository(repositoryName=repo_name, force=True),
            dry_run,
        )


def delete_regional_elbv2(session, region: str, dry_run: bool) -> None:
    elbv2 = session.client("elbv2", region_name=region)
    log(f"\n=== ELBv2 ({region}) ===")
    for lb in safe_list(elbv2, "describe_load_balancers", "LoadBalancers"):
        lb_arn = lb["LoadBalancerArn"]
        lb_name = lb["LoadBalancerName"]
        call_best_effort(
            f"delete load balancer {lb_name}",
            lambda lb_arn=lb_arn: elbv2.delete_load_balancer(LoadBalancerArn=lb_arn),
            dry_run,
        )
    for tg in safe_list(elbv2, "describe_target_groups", "TargetGroups"):
        tg_arn = tg["TargetGroupArn"]
        tg_name = tg["TargetGroupName"]
        call_best_effort(
            f"delete target group {tg_name}",
            lambda tg_arn=tg_arn: elbv2.delete_target_group(TargetGroupArn=tg_arn),
            dry_run,
        )


def delete_regional_codebuild(session, region: str, dry_run: bool) -> None:
    codebuild = session.client("codebuild", region_name=region)
    log(f"\n=== CodeBuild ({region}) ===")
    for project in safe_list(codebuild, "list_projects", "projects"):
        call_best_effort(
            f"delete CodeBuild project {project}",
            lambda project=project: codebuild.delete_project(name=project),
            dry_run,
        )


def delete_regional_lambda(session, region: str, dry_run: bool) -> None:
    lam = session.client("lambda", region_name=region)
    log(f"\n=== Lambda ({region}) ===")
    for fn in safe_paginate(lam, "list_functions", "Functions"):
        fn_name = fn["FunctionName"]
        call_best_effort(
            f"delete Lambda function {fn_name}",
            lambda fn_name=fn_name: lam.delete_function(FunctionName=fn_name),
            dry_run,
        )


def delete_regional_logs(session, region: str, dry_run: bool) -> None:
    logs = session.client("logs", region_name=region)
    log(f"\n=== CloudWatch Logs ({region}) ===")
    for group in safe_paginate(logs, "describe_log_groups", "logGroups"):
        log_group_name = group["logGroupName"]
        call_best_effort(
            f"delete log group {log_group_name}",
            lambda log_group_name=log_group_name: logs.delete_log_group(logGroupName=log_group_name),
            dry_run,
        )


def delete_regional_cloudwatch(session, region: str, dry_run: bool) -> None:
    cw = session.client("cloudwatch", region_name=region)
    log(f"\n=== CloudWatch ({region}) ===")
    for alarm in safe_list(cw, "describe_alarms", "MetricAlarms"):
        alarm_name = alarm["AlarmName"]
        call_best_effort(
            f"delete alarm {alarm_name}",
            lambda alarm_name=alarm_name: cw.delete_alarms(AlarmNames=[alarm_name]),
            dry_run,
        )
    for dashboard in safe_list(cw, "list_dashboards", "DashboardEntries"):
        dash_name = dashboard["DashboardName"]
        call_best_effort(
            f"delete dashboard {dash_name}",
            lambda dash_name=dash_name: cw.delete_dashboards(DashboardNames=[dash_name]),
            dry_run,
        )


def delete_regional_sns(session, region: str, dry_run: bool) -> None:
    sns = session.client("sns", region_name=region)
    log(f"\n=== SNS ({region}) ===")
    for topic in safe_paginate(sns, "list_topics", "Topics"):
        topic_arn = topic["TopicArn"]
        call_best_effort(
            f"delete SNS topic {topic_arn}",
            lambda topic_arn=topic_arn: sns.delete_topic(TopicArn=topic_arn),
            dry_run,
        )


def delete_regional_sqs(session, region: str, dry_run: bool) -> None:
    sqs = session.client("sqs", region_name=region)
    log(f"\n=== SQS ({region}) ===")
    for url in safe_list(sqs, "list_queues", "QueueUrls"):
        call_best_effort(
            f"delete SQS queue {url}",
            lambda url=url: sqs.delete_queue(QueueUrl=url),
            dry_run,
        )


def delete_regional_apigw(session, region: str, dry_run: bool) -> None:
    apigw = session.client("apigateway", region_name=region)
    apigwv2 = session.client("apigatewayv2", region_name=region)
    log(f"\n=== API Gateway ({region}) ===")
    for api in safe_list(apigw, "get_rest_apis", "items"):
        api_id = api["id"]
        api_name = api.get("name", api_id)
        call_best_effort(
            f"delete REST API {api_name}",
            lambda api_id=api_id: apigw.delete_rest_api(restApiId=api_id),
            dry_run,
        )
    for api in safe_list(apigwv2, "get_apis", "Items"):
        api_id = api["ApiId"]
        api_name = api.get("Name", api_id)
        call_best_effort(
            f"delete HTTP/WebSocket API {api_name}",
            lambda api_id=api_id: apigwv2.delete_api(ApiId=api_id),
            dry_run,
        )


def delete_regional_dynamodb(session, region: str, dry_run: bool) -> None:
    dynamodb = session.client("dynamodb", region_name=region)
    log(f"\n=== DynamoDB ({region}) ===")
    for table in safe_list(dynamodb, "list_tables", "TableNames"):
        call_best_effort(
            f"delete DynamoDB table {table}",
            lambda table=table: dynamodb.delete_table(TableName=table),
            dry_run,
        )


def delete_regional_rds(session, region: str, dry_run: bool) -> None:
    rds = session.client("rds", region_name=region)
    log(f"\n=== RDS ({region}) ===")
    for db in safe_list(rds, "describe_db_instances", "DBInstances"):
        identifier = db["DBInstanceIdentifier"]

        def _delete_instance() -> None:
            try:
                rds.modify_db_instance(
                    DBInstanceIdentifier=identifier,
                    DeletionProtection=False,
                    ApplyImmediately=True,
                )
            except ClientError:
                pass
            rds.delete_db_instance(
                DBInstanceIdentifier=identifier,
                SkipFinalSnapshot=True,
                DeleteAutomatedBackups=True,
            )

        call_best_effort(f"delete RDS instance {identifier}", _delete_instance, dry_run)

    for cluster in safe_list(rds, "describe_db_clusters", "DBClusters"):
        identifier = cluster["DBClusterIdentifier"]

        def _delete_cluster() -> None:
            try:
                rds.modify_db_cluster(
                    DBClusterIdentifier=identifier,
                    DeletionProtection=False,
                    ApplyImmediately=True,
                )
            except ClientError:
                pass
            rds.delete_db_cluster(
                DBClusterIdentifier=identifier,
                SkipFinalSnapshot=True,
            )

        call_best_effort(f"delete RDS cluster {identifier}", _delete_cluster, dry_run)


def delete_regional_secrets(session, region: str, dry_run: bool) -> None:
    sm = session.client("secretsmanager", region_name=region)
    log(f"\n=== Secrets Manager ({region}) ===")
    for secret in safe_paginate(sm, "list_secrets", "SecretList"):
        secret_id = secret["ARN"]
        call_best_effort(
            f"delete secret {secret_id}",
            lambda secret_id=secret_id: sm.delete_secret(
                SecretId=secret_id, ForceDeleteWithoutRecovery=True
            ),
            dry_run,
        )


def delete_regional_ssm(session, region: str, dry_run: bool) -> None:
    ssm = session.client("ssm", region_name=region)
    log(f"\n=== SSM ({region}) ===")
    for param in safe_paginate(ssm, "describe_parameters", "Parameters"):
        name = param["Name"]
        call_best_effort(
            f"delete SSM parameter {name}",
            lambda name=name: ssm.delete_parameter(Name=name),
            dry_run,
        )


def delete_regional_efs(session, region: str, dry_run: bool) -> None:
    efs = session.client("efs", region_name=region)
    log(f"\n=== EFS ({region}) ===")
    for ap in safe_paginate(efs, "describe_access_points", "AccessPoints"):
        ap_id = ap["AccessPointId"]
        call_best_effort(
            f"delete EFS access point {ap_id}",
            lambda ap_id=ap_id: efs.delete_access_point(AccessPointId=ap_id),
            dry_run,
        )
    for fs in safe_paginate(efs, "describe_file_systems", "FileSystems"):
        fs_id = fs["FileSystemId"]
        call_best_effort(
            f"delete EFS file system {fs_id}",
            lambda fs_id=fs_id: efs.delete_file_system(FileSystemId=fs_id),
            dry_run,
        )


def delete_regional_autoscaling(session, region: str, dry_run: bool) -> None:
    asg = session.client("autoscaling", region_name=region)
    log(f"\n=== Auto Scaling ({region}) ===")
    for group in safe_paginate(asg, "describe_auto_scaling_groups", "AutoScalingGroups"):
        name = group["AutoScalingGroupName"]

        def _delete_group() -> None:
            asg.update_auto_scaling_group(
                AutoScalingGroupName=name,
                MinSize=0,
                MaxSize=0,
                DesiredCapacity=0,
            )
            asg.delete_auto_scaling_group(AutoScalingGroupName=name, ForceDelete=True)

        call_best_effort(f"delete auto scaling group {name}", _delete_group, dry_run)


def delete_regional_ec2(session, region: str, dry_run: bool) -> None:
    ec2 = session.client("ec2", region_name=region)
    log(f"\n=== EC2 / VPC ({region}) ===")

    for instance in safe_paginate(ec2, "describe_instances", "Reservations"):
        for item in instance.get("Instances", []):
            instance_id = item["InstanceId"]
            call_best_effort(
                f"terminate instance {instance_id}",
                lambda instance_id=instance_id: ec2.terminate_instances(InstanceIds=[instance_id]),
                dry_run,
            )

    for lt in safe_paginate(ec2, "describe_launch_templates", "LaunchTemplates"):
        lt_id = lt["LaunchTemplateId"]
        call_best_effort(
            f"delete launch template {lt_id}",
            lambda lt_id=lt_id: ec2.delete_launch_template(LaunchTemplateId=lt_id),
            dry_run,
        )

    for eni in safe_paginate(ec2, "describe_network_interfaces", "NetworkInterfaces"):
        eni_id = eni["NetworkInterfaceId"]
        if eni.get("Status") == "in-use":
            continue
        call_best_effort(
            f"delete network interface {eni_id}",
            lambda eni_id=eni_id: ec2.delete_network_interface(NetworkInterfaceId=eni_id),
            dry_run,
        )

    for eip in safe_list(ec2, "describe_addresses", "Addresses"):
        alloc_id = eip.get("AllocationId")
        assoc_id = eip.get("AssociationId")

        def _release_eip() -> None:
            if assoc_id:
                ec2.disassociate_address(AssociationId=assoc_id)
            if alloc_id:
                ec2.release_address(AllocationId=alloc_id)

        call_best_effort(
            f"release address {alloc_id or assoc_id or 'unknown'}",
            _release_eip,
            dry_run,
        )

    for nat in safe_paginate(ec2, "describe_nat_gateways", "NatGateways"):
        nat_id = nat["NatGatewayId"]
        call_best_effort(
            f"delete NAT gateway {nat_id}",
            lambda nat_id=nat_id: ec2.delete_nat_gateway(NatGatewayId=nat_id),
            dry_run,
        )

    for igw in safe_paginate(ec2, "describe_internet_gateways", "InternetGateways"):
        igw_id = igw["InternetGatewayId"]

        def _delete_igw() -> None:
            for attachment in igw.get("Attachments", []):
                vpc_id = attachment.get("VpcId")
                if vpc_id:
                    ec2.detach_internet_gateway(
                        InternetGatewayId=igw_id,
                        VpcId=vpc_id,
                    )
            ec2.delete_internet_gateway(InternetGatewayId=igw_id)

        call_best_effort(f"delete internet gateway {igw_id}", _delete_igw, dry_run)

    for endpoint in safe_paginate(ec2, "describe_vpc_endpoints", "VpcEndpoints"):
        endpoint_id = endpoint["VpcEndpointId"]
        call_best_effort(
            f"delete VPC endpoint {endpoint_id}",
            lambda endpoint_id=endpoint_id: ec2.delete_vpc_endpoints(VpcEndpointIds=[endpoint_id]),
            dry_run,
        )

    for subnet in safe_paginate(ec2, "describe_subnets", "Subnets"):
        subnet_id = subnet["SubnetId"]
        call_best_effort(
            f"delete subnet {subnet_id}",
            lambda subnet_id=subnet_id: ec2.delete_subnet(SubnetId=subnet_id),
            dry_run,
        )

    for rtb in safe_paginate(ec2, "describe_route_tables", "RouteTables"):
        route_table_id = rtb["RouteTableId"]
        associations = rtb.get("Associations", [])
        is_main = any(assoc.get("Main") for assoc in associations)

        def _delete_route_table() -> None:
            if is_main:
                return
            ec2.delete_route_table(RouteTableId=route_table_id)

        call_best_effort(f"delete route table {route_table_id}", _delete_route_table, dry_run)

    for sg in safe_paginate(ec2, "describe_security_groups", "SecurityGroups"):
        group_id = sg["GroupId"]
        group_name = sg.get("GroupName", group_id)
        if group_name == "default":
            continue
        call_best_effort(
            f"delete security group {group_name}",
            lambda group_id=group_id: ec2.delete_security_group(GroupId=group_id),
            dry_run,
        )

    for vpc in safe_paginate(ec2, "describe_vpcs", "Vpcs"):
        vpc_id = vpc["VpcId"]
        call_best_effort(
            f"delete VPC {vpc_id}",
            lambda vpc_id=vpc_id: ec2.delete_vpc(VpcId=vpc_id),
            dry_run,
        )

    for volume in safe_paginate(ec2, "describe_volumes", "Volumes"):
        volume_id = volume["VolumeId"]
        if volume.get("State") != "available":
            continue
        call_best_effort(
            f"delete EBS volume {volume_id}",
            lambda volume_id=volume_id: ec2.delete_volume(VolumeId=volume_id),
            dry_run,
        )

    for snapshot in safe_paginate(ec2, "describe_snapshots", "Snapshots", OwnerIds=["self"]):
        snapshot_id = snapshot["SnapshotId"]
        call_best_effort(
            f"delete snapshot {snapshot_id}",
            lambda snapshot_id=snapshot_id: ec2.delete_snapshot(SnapshotId=snapshot_id),
            dry_run,
        )

    for key_pair in safe_list(ec2, "describe_key_pairs", "KeyPairs"):
        key_name = key_pair["KeyName"]
        call_best_effort(
            f"delete key pair {key_name}",
            lambda key_name=key_name: ec2.delete_key_pair(KeyName=key_name),
            dry_run,
        )


def delete_regional_cloudformation(session, region: str, dry_run: bool) -> None:
    cfn = session.client("cloudformation", region_name=region)
    log(f"\n=== CloudFormation ({region}) ===")
    statuses = [
        "CREATE_COMPLETE",
        "CREATE_FAILED",
        "ROLLBACK_COMPLETE",
        "ROLLBACK_FAILED",
        "DELETE_FAILED",
        "UPDATE_COMPLETE",
        "UPDATE_ROLLBACK_COMPLETE",
        "UPDATE_ROLLBACK_FAILED",
    ]
    for stack in safe_paginate(cfn, "list_stacks", "StackSummaries", StackStatusFilter=statuses):
        stack_name = stack["StackName"]
        call_best_effort(
            f"delete stack {stack_name}",
            lambda stack_name=stack_name: cfn.delete_stack(StackName=stack_name),
            dry_run,
        )


def cleanup_region(session, region: str, dry_run: bool) -> None:
    for label, fn in [
        ("CloudFormation", lambda: delete_regional_cloudformation(session, region, dry_run)),
        ("ECS", lambda: delete_regional_ecs(session, region, dry_run)),
        ("ELBv2", lambda: delete_regional_elbv2(session, region, dry_run)),
        ("ECR", lambda: delete_regional_ecr(session, region, dry_run)),
        ("CodeBuild", lambda: delete_regional_codebuild(session, region, dry_run)),
        ("Lambda", lambda: delete_regional_lambda(session, region, dry_run)),
        ("Logs", lambda: delete_regional_logs(session, region, dry_run)),
        ("CloudWatch", lambda: delete_regional_cloudwatch(session, region, dry_run)),
        ("SNS", lambda: delete_regional_sns(session, region, dry_run)),
        ("SQS", lambda: delete_regional_sqs(session, region, dry_run)),
        ("API Gateway", lambda: delete_regional_apigw(session, region, dry_run)),
        ("DynamoDB", lambda: delete_regional_dynamodb(session, region, dry_run)),
        ("RDS", lambda: delete_regional_rds(session, region, dry_run)),
        ("Secrets Manager", lambda: delete_regional_secrets(session, region, dry_run)),
        ("SSM", lambda: delete_regional_ssm(session, region, dry_run)),
        ("EFS", lambda: delete_regional_efs(session, region, dry_run)),
        ("Auto Scaling", lambda: delete_regional_autoscaling(session, region, dry_run)),
        ("EC2/VPC", lambda: delete_regional_ec2(session, region, dry_run)),
    ]:
        try:
            fn()
        except Exception as exc:
            log(f"  [skip] {label} sweep in {region} -> {exc}")


def list_regions(session) -> List[str]:
    ec2 = session.client("ec2", region_name="us-east-1")
    try:
        regions = ec2.describe_regions(AllRegions=False)["Regions"]
        return sorted(region["RegionName"] for region in regions)
    except ClientError:
        return []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Best-effort nuclear cleanup for an AWS account.")
    parser.add_argument("--account-id", default=DEFAULT_ACCOUNT_ID)
    parser.add_argument(
        "--direct",
        action="store_true",
        help="Use the current AWS credentials directly instead of assuming a role.",
    )
    parser.add_argument("--execute", action="store_true", help="Actually delete resources.")
    parser.add_argument(
        "--region",
        action="append",
        dest="regions",
        help="Limit cleanup to a specific AWS region. Can be repeated.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dry_run = not args.execute

    log(f"→ Assuming role in account {args.account_id}")
    sm = get_session_manager()
    session = sm.get_session(account_id=args.account_id)
    log(f"✓ Successfully assumed role in account {args.account_id}")

    regions = args.regions or ["us-east-1"]

    log("\n=== Cleanup Plan ===")
    log(f"Account: {args.account_id}")
    log(f"Mode: {'DRY RUN' if dry_run else 'EXECUTE'}")
    log(f"Regions: {', '.join(regions)}")

    delete_s3(session, dry_run)
    delete_cloudfront(session, dry_run)

    for region in regions:
        # Re-assume role before each region to avoid token expiry
        session = sm.get_session(account_id=args.account_id)
        cleanup_region(session, region, dry_run)

    log("\n=== Cleanup Complete ===")
    if dry_run:
        log("Re-run with --execute to apply the deletions.")
    return 0


def run() -> int:
    args = parse_args()
    dry_run = not args.execute

    log(f"-> Assuming role in account {args.account_id}")
    if args.direct:
        session = boto3.Session()
        log(f"[ok] Using direct session for account {args.account_id}")
    else:
        sm = get_session_manager()
        session = sm.get_session(account_id=args.account_id)
        log(f"[ok] Successfully assumed role in account {args.account_id}")

    regions = args.regions or ["us-east-1"]

    log("\n=== Cleanup Plan ===")
    log(f"Account: {args.account_id}")
    log(f"Mode: {'DRY RUN' if dry_run else 'EXECUTE'}")
    log(f"Regions: {', '.join(regions)}")

    for label, fn in [
        ("Resource Explorer", lambda: delete_resource_explorer(session, dry_run)),
        ("Athena", lambda: delete_athena(session, dry_run)),
        ("App Runner", lambda: delete_apprunner(session, dry_run)),
        ("Cost Explorer", lambda: delete_cost_explorer(session, dry_run)),
        ("S3", lambda: delete_s3(session, dry_run)),
        ("CloudFront", lambda: delete_cloudfront(session, dry_run)),
    ]:
        try:
            fn()
        except Exception as exc:
            log(f"  [skip] {label} sweep -> {exc}")

    for region in regions:
        try:
            # Re-assume role before each region to avoid token expiry
            # session_manager.get_session() has built-in caching and only
            # re-assumes when credentials are within 5 min of expiry
            if not args.direct:
                session = sm.get_session(account_id=args.account_id)
            cleanup_region(session, region, dry_run)
        except Exception as exc:
            log(f"  [skip] region {region} -> {exc}")

    log("\n=== Cleanup Complete ===")
    if dry_run:
        log("Re-run with --execute to apply the deletions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
