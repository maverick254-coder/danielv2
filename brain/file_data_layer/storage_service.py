# brain/storage_service.py
"""
Cloud Storage Service Integration
Supports AWS S3, Azure Blob Storage, Google Cloud Storage, and local fallback
"""

import os
import io
import hashlib
import logging
from typing import Optional, Dict, List, BinaryIO
from datetime import datetime, timedelta
from abc import ABC, abstractmethod
from urllib.parse import quote

logger = logging.getLogger(__name__)


class StorageServiceBase(ABC):
    """Base class for storage services"""
    
    @abstractmethod
    def upload(self, file_path: str, local_file: BinaryIO, metadata: Dict = None) -> Dict:
        """Upload file to storage"""
        pass
    
    @abstractmethod
    def download(self, file_path: str) -> BinaryIO:
        """Download file from storage"""
        pass
    
    @abstractmethod
    def delete(self, file_path: str) -> bool:
        """Delete file from storage"""
        pass
    
    @abstractmethod
    def get_download_url(self, file_path: str, expires_in: int = 3600) -> str:
        """Get temporary download URL"""
        pass
    
    @abstractmethod
    def list_files(self, prefix: str = "") -> List[Dict]:
        """List files in storage"""
        pass
    
    @abstractmethod
    def get_file_info(self, file_path: str) -> Dict:
        """Get file metadata"""
        pass


class S3StorageService(StorageServiceBase):
    """AWS S3 Storage Service"""
    
    def __init__(
        self,
        bucket: str = os.getenv("AWS_S3_BUCKET", "daniel-ai-files"),
        region: str = os.getenv("AWS_REGION", "us-east-1"),
        access_key: str = os.getenv("AWS_ACCESS_KEY_ID"),
        secret_key: str = os.getenv("AWS_SECRET_ACCESS_KEY"),
        endpoint_url: Optional[str] = os.getenv("AWS_S3_ENDPOINT"),
        force_path_style: bool = os.getenv("AWS_S3_FORCE_PATH_STYLE", "false").lower() == "true",
        signature_version: Optional[str] = os.getenv("AWS_S3_SIGNATURE_VERSION")
    ):
        """Initialize S3 storage service"""
        try:
            import boto3
            from botocore.config import Config

            config_kwargs = {}
            if force_path_style:
                config_kwargs["s3"] = {"addressing_style": "path"}
            if signature_version:
                config_kwargs["signature_version"] = signature_version

            config = Config(**config_kwargs) if config_kwargs else None

            client_kwargs = {
                "service_name": "s3",
                "region_name": region,
                "aws_access_key_id": access_key,
                "aws_secret_access_key": secret_key,
            }
            if endpoint_url:
                client_kwargs["endpoint_url"] = endpoint_url
            if config is not None:
                client_kwargs["config"] = config

            self.s3_client = boto3.client(**client_kwargs)
            self.bucket = bucket
            self.region = region
            if endpoint_url:
                logger.info(f"✅ S3-compatible storage initialized (bucket: {bucket}, endpoint: {endpoint_url})")
            else:
                logger.info(f"✅ S3 Storage initialized (bucket: {bucket}, region: {region})")
        except ImportError:
            logger.error("❌ boto3 not installed. Install with: pip install boto3")
            raise
        except Exception as e:
            logger.error(f"❌ Failed to initialize S3: {e}")
            raise
    
    def upload(self, file_path: str, local_file: BinaryIO, metadata: Dict = None) -> Dict:
        """Upload file to S3"""
        try:
            # Calculate checksum
            file_content = local_file.read()
            checksum = hashlib.sha256(file_content).hexdigest()
            
            # Prepare metadata
            tags = metadata.get("tags", []) if metadata else []
            extra_args = {
                "Metadata": {
                    "checksum": checksum,
                    "tags": ",".join(tags) if tags else "",
                    "upload_date": datetime.utcnow().isoformat(),
                }
            }
            
            # Upload to S3
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=file_path,
                Body=file_content,
                ContentType=metadata.get("mime_type", "application/octet-stream") if metadata else "application/octet-stream",
                Metadata=extra_args["Metadata"],
            )
            
            logger.info(f"✅ File uploaded to S3: s3://{self.bucket}/{file_path}")
            
            return {
                "status": "success",
                "storage_service": "s3",
                "s3_key": file_path,
                "s3_bucket": self.bucket,
                "checksum": checksum,
                "size": len(file_content),
            }
        except Exception as e:
            logger.error(f"❌ S3 upload failed: {e}")
            raise
    
    def download(self, file_path: str) -> BinaryIO:
        """Download file from S3"""
        try:
            response = self.s3_client.get_object(Bucket=self.bucket, Key=file_path)
            return io.BytesIO(response["Body"].read())
        except Exception as e:
            logger.error(f"❌ S3 download failed: {e}")
            raise
    
    def delete(self, file_path: str) -> bool:
        """Delete file from S3"""
        try:
            self.s3_client.delete_object(Bucket=self.bucket, Key=file_path)
            logger.info(f"✅ File deleted from S3: {file_path}")
            return True
        except Exception as e:
            logger.error(f"❌ S3 delete failed: {e}")
            return False
    
    def get_download_url(self, file_path: str, expires_in: int = 3600) -> str:
        """Get S3 pre-signed download URL"""
        try:
            url = self.s3_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": file_path},
                ExpiresIn=expires_in,
            )
            return url
        except Exception as e:
            logger.error(f"❌ Failed to generate S3 URL: {e}")
            raise
    
    def list_files(self, prefix: str = "") -> List[Dict]:
        """List files in S3 bucket"""
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket,
                Prefix=prefix,
            )
            
            files = []
            for obj in response.get("Contents", []):
                files.append({
                    "key": obj["Key"],
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"],
                    "storage_class": obj["StorageClass"],
                })
            
            return files
        except Exception as e:
            logger.error(f"❌ S3 list failed: {e}")
            return []
    
    def get_file_info(self, file_path: str) -> Dict:
        """Get S3 file metadata"""
        try:
            response = self.s3_client.head_object(Bucket=self.bucket, Key=file_path)
            return {
                "key": file_path,
                "size": response["ContentLength"],
                "last_modified": response["LastModified"],
                "content_type": response.get("ContentType"),
                "metadata": response.get("Metadata", {}),
            }
        except Exception as e:
            logger.error(f"❌ S3 head object failed: {e}")
            return {}


class AzureBlobStorageService(StorageServiceBase):
    """Azure Blob Storage Service"""
    
    def __init__(
        self,
        connection_string: str = os.getenv("AZURE_STORAGE_CONNECTION_STRING"),
        container: str = os.getenv("AZURE_CONTAINER_NAME", "daniel-ai-files"),
    ):
        """Initialize Azure Blob Storage service"""
        try:
            from azure.storage.blob import BlobServiceClient
            self.blob_service_client = BlobServiceClient.from_connection_string(connection_string)
            self.container_client = self.blob_service_client.get_container_client(container)
            self.container = container
            logger.info(f"✅ Azure Blob Storage initialized (container: {container})")
        except ImportError:
            logger.error("❌ azure-storage-blob not installed. Install with: pip install azure-storage-blob")
            raise
        except Exception as e:
            logger.error(f"❌ Failed to initialize Azure Blob Storage: {e}")
            raise
    
    def upload(self, file_path: str, local_file: BinaryIO, metadata: Dict = None) -> Dict:
        """Upload file to Azure Blob Storage"""
        try:
            file_content = local_file.read()
            checksum = hashlib.sha256(file_content).hexdigest()
            
            blob_client = self.container_client.get_blob_client(file_path)
            blob_client.upload_blob(file_content, overwrite=True)
            
            logger.info(f"✅ File uploaded to Azure: {self.container}/{file_path}")
            
            return {
                "status": "success",
                "storage_service": "azure",
                "azure_container": self.container,
                "azure_blob": file_path,
                "checksum": checksum,
                "size": len(file_content),
            }
        except Exception as e:
            logger.error(f"❌ Azure upload failed: {e}")
            raise
    
    def download(self, file_path: str) -> BinaryIO:
        """Download file from Azure Blob Storage"""
        try:
            blob_client = self.container_client.get_blob_client(file_path)
            download_stream = blob_client.download_blob()
            return io.BytesIO(download_stream.readall())
        except Exception as e:
            logger.error(f"❌ Azure download failed: {e}")
            raise
    
    def delete(self, file_path: str) -> bool:
        """Delete file from Azure Blob Storage"""
        try:
            blob_client = self.container_client.get_blob_client(file_path)
            blob_client.delete_blob()
            logger.info(f"✅ File deleted from Azure: {file_path}")
            return True
        except Exception as e:
            logger.error(f"❌ Azure delete failed: {e}")
            return False
    
    def get_download_url(self, file_path: str, expires_in: int = 3600) -> str:
        """Get Azure SAS download URL"""
        try:
            from azure.storage.blob import generate_blob_sas, BlobSasPermissions
            
            sas_token = generate_blob_sas(
                account_name=self.blob_service_client.account_name,
                container_name=self.container,
                blob_name=file_path,
                account_key=self.blob_service_client.credential.account_key,
                permission=BlobSasPermissions(read=True),
                expiry=datetime.utcnow() + timedelta(seconds=expires_in),
            )
            
            blob_client = self.container_client.get_blob_client(file_path)
            return f"{blob_client.url}?{sas_token}"
        except Exception as e:
            logger.error(f"❌ Failed to generate Azure URL: {e}")
            raise
    
    def list_files(self, prefix: str = "") -> List[Dict]:
        """List files in Azure container"""
        try:
            files = []
            for blob in self.container_client.list_blobs(name_starts_with=prefix):
                files.append({
                    "name": blob.name,
                    "size": blob.size,
                    "last_modified": blob.last_modified,
                })
            return files
        except Exception as e:
            logger.error(f"❌ Azure list failed: {e}")
            return []
    
    def get_file_info(self, file_path: str) -> Dict:
        """Get Azure blob metadata"""
        try:
            blob_client = self.container_client.get_blob_client(file_path)
            properties = blob_client.get_blob_properties()
            return {
                "name": file_path,
                "size": properties.size,
                "last_modified": properties.last_modified,
                "content_type": properties.content_settings.content_type,
            }
        except Exception as e:
            logger.error(f"❌ Azure get properties failed: {e}")
            return {}


class LocalStorageService(StorageServiceBase):
    """Local File System Storage Service (for development/testing)"""
    
    def __init__(self, base_path: str = "data/uploads"):
        """Initialize local storage service"""
        self.base_path = base_path
        os.makedirs(base_path, exist_ok=True)
        logger.info(f"✅ Local storage initialized (path: {base_path})")
    
    def upload(self, file_path: str, local_file: BinaryIO, metadata: Dict = None) -> Dict:
        """Upload file to local storage"""
        try:
            full_path = os.path.join(self.base_path, file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            
            file_content = local_file.read()
            checksum = hashlib.sha256(file_content).hexdigest()
            
            with open(full_path, "wb") as f:
                f.write(file_content)
            
            logger.info(f"✅ File uploaded locally: {full_path}")
            
            return {
                "status": "success",
                "storage_service": "local",
                "local_path": full_path,
                "checksum": checksum,
                "size": len(file_content),
            }
        except Exception as e:
            logger.error(f"❌ Local upload failed: {e}")
            raise
    
    def download(self, file_path: str) -> BinaryIO:
        """Download file from local storage"""
        try:
            full_path = os.path.join(self.base_path, file_path)
            with open(full_path, "rb") as f:
                return io.BytesIO(f.read())
        except Exception as e:
            logger.error(f"❌ Local download failed: {e}")
            raise
    
    def delete(self, file_path: str) -> bool:
        """Delete file from local storage"""
        try:
            full_path = os.path.join(self.base_path, file_path)
            os.remove(full_path)
            logger.info(f"✅ File deleted locally: {full_path}")
            return True
        except Exception as e:
            logger.error(f"❌ Local delete failed: {e}")
            return False
    
    def get_download_url(self, file_path: str, expires_in: int = 3600) -> str:
        """Get local file URL (for development)"""
        return f"/api/files/download/{quote(file_path)}"
    
    def list_files(self, prefix: str = "") -> List[Dict]:
        """List files in local storage"""
        try:
            files = []
            search_path = os.path.join(self.base_path, prefix)
            
            if os.path.exists(search_path):
                for root, dirs, filenames in os.walk(search_path):
                    for filename in filenames:
                        full_path = os.path.join(root, filename)
                        rel_path = os.path.relpath(full_path, self.base_path)
                        stat_info = os.stat(full_path)
                        
                        files.append({
                            "path": rel_path,
                            "size": stat_info.st_size,
                            "last_modified": datetime.fromtimestamp(stat_info.st_mtime),
                        })
            
            return files
        except Exception as e:
            logger.error(f"❌ Local list failed: {e}")
            return []
    
    def get_file_info(self, file_path: str) -> Dict:
        """Get local file metadata"""
        try:
            full_path = os.path.join(self.base_path, file_path)
            stat_info = os.stat(full_path)
            
            return {
                "path": file_path,
                "size": stat_info.st_size,
                "last_modified": datetime.fromtimestamp(stat_info.st_mtime),
            }
        except Exception as e:
            logger.error(f"❌ Local get info failed: {e}")
            return {}


def get_storage_service(
    service_type: str = os.getenv("STORAGE_SERVICE", "s3")
) -> StorageServiceBase:
    """
    Factory function to get appropriate storage service
    
    Args:
        service_type: 's3', 'azure', or 'local'
    
    Returns:
        Storage service instance
    """
    if service_type == "s3":
        return S3StorageService()
    elif service_type == "azure":
        return AzureBlobStorageService()
    elif service_type == "local":
        return LocalStorageService()
    else:
        logger.warning(f"Unknown storage service '{service_type}', defaulting to local")
        return LocalStorageService()
