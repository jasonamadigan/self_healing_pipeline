#!/usr/bin/env python3
"""
Test State Persistence
======================

Quick test to verify that the agent remembers its last fetch time
across restarts.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from ai_agent.config import load_config
from ai_agent.log_fetcher import LogFetcher


def main():
    """Test state persistence."""
    print("=" * 60)
    print("Testing Agent State Persistence")
    print("=" * 60)

    # Load config
    config = load_config()
    print(f"\nState directory: {config.state_dir}")
    print(f"State file will be: {config.state_dir / 'last_fetch_time.json'}")

    # Create first fetcher instance
    print("\n1. Creating first LogFetcher instance...")
    fetcher1 = LogFetcher(config)

    if fetcher1._last_fetch_time:
        print(f"   ✓ Loaded previous fetch time: {fetcher1._last_fetch_time.isoformat()}")
    else:
        print("   ℹ No previous fetch time found (fresh start)")

    # Simulate a fetch by updating the timestamp
    print("\n2. Simulating a log fetch...")
    test_time = datetime.now(timezone.utc)
    fetcher1._save_last_fetch_time(test_time)
    print(f"   ✓ Saved fetch time: {test_time.isoformat()}")

    # Create second fetcher instance (simulating restart)
    print("\n3. Creating second LogFetcher instance (simulating restart)...")
    fetcher2 = LogFetcher(config)

    if fetcher2._last_fetch_time:
        print(f"   ✓ Successfully loaded saved time: {fetcher2._last_fetch_time.isoformat()}")

        # Verify they match
        if fetcher2._last_fetch_time == test_time:
            print("   ✓ Times match! Persistence working correctly.")
        else:
            print("   ✗ Times don't match (should not happen)")
            return 1
    else:
        print("   ✗ Failed to load saved time")
        return 1

    # Test reset functionality
    print("\n4. Testing reset functionality...")
    fetcher2.reset_fetch_time()
    print("   ✓ Reset fetch time")

    # Verify reset worked
    fetcher3 = LogFetcher(config)
    if fetcher3._last_fetch_time is None:
        print("   ✓ Reset verified - no fetch time loaded")
    else:
        print("   ✗ Reset failed - time still exists")
        return 1

    print("\n" + "=" * 60)
    print("✓ All state persistence tests passed!")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
