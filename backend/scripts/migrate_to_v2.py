"""
Migration Script - Phase 5

Migrate applications from v1.0 to v2.0 analysis.

Usage:
    python migrate_to_v2.py --all                    # Migrate all apps
    python migrate_to_v2.py --app APP_ID             # Migrate single app
    python migrate_to_v2.py --stats                  # Show migration stats
    python migrate_to_v2.py --batch-size 5           # Custom batch size
"""

import asyncio
import argparse
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from api.core.services.analysis_migration_service import AnalysisMigrationService


async def migrate_single_app(app_id: str, force: bool = False):
    """Migrate a single application."""
    print(f"\n{'='*60}")
    print(f"Migrating Application: {app_id}")
    print(f"{'='*60}\n")
    
    result = await AnalysisMigrationService.migrate_to_v2(app_id, force=force)
    
    if result['success']:
        print(f"✓ {result['message']}")
        print(f"  Version: {result.get('version', 'unknown')}")
    else:
        print(f"✗ {result.get('error', 'Unknown error')}")
    
    return result


async def migrate_all_apps(batch_size: int = 10):
    """Migrate all applications."""
    print(f"\n{'='*60}")
    print(f"Bulk Migration - Batch Size: {batch_size}")
    print(f"{'='*60}\n")
    
    result = await AnalysisMigrationService.migrate_all_applications(batch_size=batch_size)
    
    print(f"\n{'='*60}")
    print(f"Migration Complete")
    print(f"{'='*60}")
    print(f"Total: {result['total']}")
    print(f"Migrated: {result['migrated']}")
    print(f"Failed: {result['failed']}")
    print(f"Success Rate: {round(result['migrated'] / result['total'] * 100, 2)}%")
    
    if result.get('errors'):
        print(f"\nErrors:")
        for error in result['errors'][:10]:  # Show first 10 errors
            print(f"  - {error['app_id']}: {error['error']}")
        
        if len(result['errors']) > 10:
            print(f"  ... and {len(result['errors']) - 10} more")
    
    return result


def show_stats():
    """Show migration statistics."""
    print(f"\n{'='*60}")
    print(f"Migration Statistics")
    print(f"{'='*60}\n")
    
    stats = AnalysisMigrationService.get_migration_stats()
    
    print(f"Total Applications: {stats['total_applications']}")
    print(f"v1.0 Analysis: {stats['v1_analysis']}")
    print(f"v2.0 Analysis: {stats['v2_analysis']}")
    print(f"No Analysis: {stats['no_analysis']}")
    print(f"Migration Progress: {stats['migration_progress']}%")
    
    # Progress bar
    progress = int(stats['migration_progress'])
    bar_length = 40
    filled = int(bar_length * progress / 100)
    bar = '█' * filled + '░' * (bar_length - filled)
    print(f"\n[{bar}] {progress}%")
    
    return stats


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Migrate applications from v1.0 to v2.0 analysis'
    )
    
    parser.add_argument(
        '--all',
        action='store_true',
        help='Migrate all applications'
    )
    
    parser.add_argument(
        '--app',
        type=str,
        help='Migrate a single application by ID'
    )
    
    parser.add_argument(
        '--stats',
        action='store_true',
        help='Show migration statistics'
    )
    
    parser.add_argument(
        '--batch-size',
        type=int,
        default=10,
        help='Batch size for bulk migration (default: 10)'
    )
    
    parser.add_argument(
        '--force',
        action='store_true',
        help='Force re-analysis even if v2.0 exists'
    )
    
    args = parser.parse_args()
    
    # Show stats
    if args.stats:
        show_stats()
        return
    
    # Migrate single app
    if args.app:
        result = await migrate_single_app(args.app, force=args.force)
        sys.exit(0 if result['success'] else 1)
    
    # Migrate all apps
    if args.all:
        result = await migrate_all_apps(batch_size=args.batch_size)
        sys.exit(0 if result['success'] else 1)
    
    # No action specified
    parser.print_help()
    sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())
