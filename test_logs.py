#!/usr/bin/env python3
"""
CloudWatch Logs Test Script - Project1 Self-Healing DevOps Pipeline
============================================
This script verifies that logs are being shipped to CloudWatch
and that we can retrieve them via Boto3.

This is the foundation for the AI Agent in Sprint 3.

Usage:
    python test_logs.py
    python test_logs.py --errors-only
    python test_logs.py --last-minutes 5
"""

import argparse
import boto3
from datetime import datetime, timedelta
import json
import sys


# Configuration
LOG_GROUP_NAME = "/project1-self_healing_devops_pipeline/application"
AWS_REGION = "us-east-1"


def get_logs_client():
    """Create a CloudWatch Logs client."""
    return boto3.client("logs", region_name=AWS_REGION)


def list_log_groups(client):
    """List all log groups matching our prefix."""
    response = client.describe_log_groups(
        logGroupNamePrefix="/project1-self_healing_devops_pipeline"
    )
    return response.get("logGroups", [])


def list_log_streams(client, log_group_name):
    """List log streams in a log group."""
    try:
        response = client.describe_log_streams(
            logGroupName=log_group_name,
            orderBy="LastEventTime",
            descending=True,
            limit=5
        )
        return response.get("logStreams", [])
    except client.exceptions.ResourceNotFoundException:
        return []


def get_recent_logs(client, log_group_name, minutes=10, filter_pattern=None):
    """
    Fetch recent log events from CloudWatch.

    Args:
        client: Boto3 CloudWatch Logs client
        log_group_name: Name of the log group
        minutes: How far back to look (default 10 minutes)
        filter_pattern: CloudWatch filter pattern (e.g., "ERROR")

    Returns:
        List of log events
    """
    # Calculate time range using UTC timezone-aware datetimes
    from datetime import timezone
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=minutes)

    # Convert to milliseconds since epoch
    start_ms = int(start_time.timestamp() * 1000)
    end_ms = int(end_time.timestamp() * 1000)
    
    try:
        kwargs = {
            "logGroupName": log_group_name,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": 100
        }
        
        if filter_pattern:
            kwargs["filterPattern"] = filter_pattern
        
        response = client.filter_log_events(**kwargs)
        return response.get("events", [])
    
    except client.exceptions.ResourceNotFoundException:
        print(f"❌ Log group '{log_group_name}' not found!")
        print("   The CloudWatch Agent may not have created it yet.")
        print("   Try triggering some logs first:")
        print(f"   curl http://<EC2_IP>:5000/crash/divide")
        return []


def get_error_logs(client, log_group_name, minutes=30):
    """
    Fetch only ERROR level logs.
    
    This is what the AI Agent will use to detect crashes.
    """
    return get_recent_logs(
        client,
        log_group_name,
        minutes=minutes,
        filter_pattern="ERROR"
    )


def format_log_event(event):
    """Format a log event for display."""
    timestamp = datetime.fromtimestamp(event["timestamp"] / 1000)
    message = event["message"].strip()
    return f"[{timestamp}] {message}"


def main():
    parser = argparse.ArgumentParser(
        description="Test CloudWatch Logs retrieval for Project1 Self-Healing DevOps Pipeline"
    )
    parser.add_argument(
        "--errors-only",
        action="store_true",
        help="Only show ERROR level logs"
    )
    parser.add_argument(
        "--last-minutes",
        type=int,
        default=10,
        help="How many minutes of logs to fetch (default: 10)"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )
    args = parser.parse_args()
    
    print("=" * 60)
    print("CloudWatch Logs Test - Project1 Self-Healing DevOps Pipeline")
    print("=" * 60)
    print()
    
    # Create client
    client = get_logs_client()
    
    # List log groups
    print("📁 Checking log groups...")
    log_groups = list_log_groups(client)
    
    if not log_groups:
        print("❌ No log groups found with prefix '/project1-self_healing_devops_pipeline'")
        print("   This could mean:")
        print("   1. CloudWatch Agent hasn't started yet")
        print("   2. No logs have been generated yet")
        print("   3. IAM permissions are missing")
        print()
        print("   Try these steps:")
        print("   1. SSH to EC2 and check agent: sudo systemctl status amazon-cloudwatch-agent")
        print("   2. Trigger some logs: curl http://<EC2_IP>:5000/health")
        print("   3. Wait 1-2 minutes for logs to appear")
        sys.exit(1)
    
    print(f"✅ Found {len(log_groups)} log group(s):")
    for lg in log_groups:
        print(f"   - {lg['logGroupName']}")
    print()
    
    # List log streams
    print(f"📊 Checking log streams in {LOG_GROUP_NAME}...")
    streams = list_log_streams(client, LOG_GROUP_NAME)
    
    if not streams:
        print("❌ No log streams found")
        print("   The CloudWatch Agent may not have sent any logs yet.")
        sys.exit(1)
    
    print(f"✅ Found {len(streams)} log stream(s):")
    for stream in streams:
        last_event = stream.get("lastEventTimestamp", 0)
        if last_event:
            last_time = datetime.fromtimestamp(last_event / 1000)
            print(f"   - {stream['logStreamName']} (last event: {last_time})")
        else:
            print(f"   - {stream['logStreamName']}")
    print()
    
    # Fetch logs
    if args.errors_only:
        print(f"🔍 Fetching ERROR logs from last {args.last_minutes} minutes...")
        events = get_error_logs(client, LOG_GROUP_NAME, minutes=args.last_minutes)
    else:
        print(f"🔍 Fetching all logs from last {args.last_minutes} minutes...")
        events = get_recent_logs(client, LOG_GROUP_NAME, minutes=args.last_minutes)
    
    print()
    
    if not events:
        print("📭 No log events found in the specified time range.")
        if args.errors_only:
            print("   Try triggering an error:")
            print("   curl http://<EC2_IP>:5000/crash/divide")
        else:
            print("   Try triggering some activity:")
            print("   curl http://<EC2_IP>:5000/health")
        sys.exit(0)
    
    print(f"📜 Found {len(events)} log event(s):")
    print("-" * 60)
    
    if args.json:
        # JSON output for programmatic use
        output = [{
            "timestamp": event["timestamp"],
            "message": event["message"],
            "logStreamName": event.get("logStreamName", "")
        } for event in events]
        print(json.dumps(output, indent=2))
    else:
        # Human-readable output
        for event in events:
            print(format_log_event(event))
            print()
    
    print("-" * 60)
    print()
    print("✅ CloudWatch Logs retrieval working!")
    print("   You're ready for Sprint 3 (AI Agent development)")


if __name__ == "__main__":
    main()
