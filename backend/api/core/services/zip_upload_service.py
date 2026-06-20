"""
ZIP Upload Service - Handles ZIP file uploads and analysis for deployments.

This service:
1. Receives ZIP file uploads from the frontend
2. Stores them in the user's S3 bucket
3. Extracts and analyzes the code (similar to GitHub analysis)
4. Integrates with the existing deployment pipeline
"""

import boto3
import zipfile
import tempfile
import shutil
import os
from typing import Dict, Optional, Any
from pathlib import Path
from datetime import datetime


class ZipUploadService:
    """
    Service for handling ZIP file uploads and code analysis.
    
    Flow:
    1. User uploads ZIP → stored in S3 (user's tenant bucket)
    2. ZIP is extracted to temp directory
    3. Code is analyzed using the same AI analyzer as GitHub
    4. Analysis results stored in Firestore
    5. Deployment pipeline uses S3 source instead of GitHub
    """
    
    def __init__(self, session: Optional[boto3.Session] = None):
        """
        Initialize ZIP upload service.
        
        Args:
            session: boto3 Session (user's tenant account)
        """
        self.session = session or boto3.Session()
        self.s3 = self.session.client('s3')
        self.region = self.session.region_name or 'us-east-1'
    
    async def ensure_uploads_bucket(self) -> str:
        """
        Ensure the uploads S3 bucket exists in the tenant account.
        Creates it if it doesn't exist.
        
        Returns:
            Bucket name
        """
        try:
            sts = self.session.client('sts')
            account_id = sts.get_caller_identity()['Account']
        except Exception:
            account_id = "shared"
        
        bucket_name = f"opsynth-uploads-{account_id}-{self.region}"
        
        try:
            self.s3.head_bucket(Bucket=bucket_name)
            return bucket_name
        except Exception:
            pass
        
        print(f"→ Creating uploads bucket: {bucket_name}")
        
        try:
            if self.region == 'us-east-1':
                self.s3.create_bucket(Bucket=bucket_name)
            else:
                self.s3.create_bucket(
                    Bucket=bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': self.region}
                )
            
            # Block public access
            self.s3.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': True,
                    'RestrictPublicBuckets': True,
                }
            )
            
            # Set lifecycle policy to auto-delete old uploads (90 days)
            self.s3.put_bucket_lifecycle_configuration(
                Bucket=bucket_name,
                LifecycleConfiguration={
                    'Rules': [{
                        'ID': 'cleanup-old-uploads',
                        'Status': 'Enabled',
                        'Filter': {'Prefix': ''},
                        'Expiration': {'Days': 90},
                    }]
                }
            )
            
            print(f"✓ Uploads bucket created: {bucket_name}")
            return bucket_name
            
        except Exception as e:
            if 'BucketAlreadyOwnedByYou' in str(e):
                return bucket_name
            raise
    
    async def upload_zip(
        self,
        file_content: bytes,
        app_id: str,
        original_filename: str,
    ) -> Dict[str, Any]:
        """
        Upload a ZIP file to S3.
        
        Args:
            file_content: Raw bytes of the ZIP file
            app_id: Application ID
            original_filename: Original filename from upload
            
        Returns:
            Dict with bucket, key, and metadata
        """
        bucket_name = await self.ensure_uploads_bucket()
        
        # Generate unique key
        timestamp = int(datetime.utcnow().timestamp())
        s3_key = f"apps/{app_id}/source/{timestamp}.zip"
        
        # Validate it's a valid ZIP
        try:
            import io
            with zipfile.ZipFile(io.BytesIO(file_content), 'r') as zf:
                file_count = len(zf.namelist())
                # Check for zip bombs (too many files or too large)
                total_size = sum(info.file_size for info in zf.infolist())
                if total_size > 500 * 1024 * 1024:  # 500MB uncompressed limit
                    raise ValueError("ZIP file too large (max 500MB uncompressed)")
                if file_count > 10000:
                    raise ValueError("ZIP file has too many files (max 10,000)")
        except zipfile.BadZipFile:
            raise ValueError("Invalid ZIP file")
        
        print(f"→ Uploading ZIP to s3://{bucket_name}/{s3_key}")
        print(f"  Size: {len(file_content) / (1024*1024):.1f} MB, Files: {file_count}")
        
        # Upload to S3
        self.s3.put_object(
            Bucket=bucket_name,
            Key=s3_key,
            Body=file_content,
            ContentType='application/zip',
            Metadata={
                'app_id': app_id,
                'original_filename': original_filename,
                'uploaded_at': datetime.utcnow().isoformat(),
            }
        )
        
        print(f"✓ ZIP uploaded to S3")
        
        return {
            "bucket": bucket_name,
            "key": s3_key,
            "size_bytes": len(file_content),
            "file_count": file_count,
            "original_filename": original_filename,
            "uploaded_at": datetime.utcnow().isoformat(),
        }
    
    async def analyze_zip(
        self,
        bucket: str,
        key: str,
        app_id: str,
    ) -> Dict[str, Any]:
        """
        Download ZIP from S3, extract, and analyze the code.
        Uses the same AI analyzer as GitHub repos.
        
        Args:
            bucket: S3 bucket name
            key: S3 object key
            app_id: Application ID
            
        Returns:
            Code analysis results (same format as GitHub analysis)
        """
        print(f"→ Analyzing ZIP from s3://{bucket}/{key}")
        
        # Create temp directory for extraction
        temp_dir = tempfile.mkdtemp(prefix=f"opsynth-zip-{app_id[:8]}-")
        
        try:
            # Download ZIP from S3
            zip_path = os.path.join(temp_dir, "source.zip")
            self.s3.download_file(bucket, key, zip_path)
            
            # Extract ZIP
            extract_dir = os.path.join(temp_dir, "extracted")
            os.makedirs(extract_dir, exist_ok=True)
            
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extractall(extract_dir)
            
            # Handle case where ZIP contains a single root folder
            extracted_contents = os.listdir(extract_dir)
            if len(extracted_contents) == 1:
                single_item = os.path.join(extract_dir, extracted_contents[0])
                if os.path.isdir(single_item):
                    # Move contents up one level
                    extract_dir = single_item
                    print(f"  ZIP has single root folder: {extracted_contents[0]}")
            
            print(f"✓ ZIP extracted to {extract_dir}")
            
            # Run AI code analysis on extracted files
            analysis = await self._analyze_extracted_code(extract_dir, app_id)
            
            return analysis
            
        finally:
            # Cleanup temp directory
            try:
                shutil.rmtree(temp_dir)
            except Exception as e:
                print(f"⚠ Failed to cleanup temp dir: {e}")
    
    async def _analyze_extracted_code(
        self,
        extract_dir: str,
        app_id: str,
    ) -> Dict[str, Any]:
        """
        Analyze extracted code using the AI code analyzer.
        
        This mimics the GitHub analysis but works on local files.
        """
        from core.services.ai_code_analyzer import AICodeAnalyzer
        
        # Create AI analyzer with None github service (not needed for local analysis)
        ai_analyzer = AICodeAnalyzer(github_service=None)
        
        # Run analysis on local directory
        analysis = await ai_analyzer.analyze_local_directory(extract_dir)
        
        return analysis
    
    def get_s3_source_location(self, bucket: str, key: str) -> str:
        """
        Get the S3 source location string for CodeBuild.
        
        Args:
            bucket: S3 bucket name
            key: S3 object key
            
        Returns:
            S3 location string for CodeBuild source
        """
        return f"{bucket}/{key}"
