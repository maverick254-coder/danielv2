# brain/file_manager.py
"""
File Manager - Orchestrates file storage, metadata, and operations
Integrates with PostgreSQL database and cloud storage services
"""

import os
import uuid
import hashlib
import logging
from typing import Dict, List, Optional, BinaryIO
from datetime import datetime
from io import BytesIO

from brain.file_data_layer.database import get_database_manager
from brain.file_data_layer.storage_service import get_storage_service

logger = logging.getLogger(__name__)


class FileManager:
    """Manages file operations with PostgreSQL + cloud storage"""
    
    def __init__(self, storage_service_type: str = "s3"):
        """
        Initialize file manager
        
        Args:
            storage_service_type: 's3', 'azure', or 'local'
        """
        self.db = get_database_manager()
        self.storage = get_storage_service(storage_service_type)
        self.storage_type = storage_service_type
        logger.info(f"âœ… FileManager initialized (storage: {storage_service_type})")
    
    # ==================== FILE UPLOAD ====================
    
    def upload_file(
        self,
        file_obj: BinaryIO,
        filename: str,
        description: str = "",
        tags: List[str] = None,
        uploader_id: str = "default_user",
        is_public: bool = False,
    ) -> Dict:
        """
        Upload file to storage and record metadata in database
        
        Args:
            file_obj: File object to upload
            filename: Original filename
            description: File description
            tags: List of tags for searching
            uploader_id: ID of user uploading
            is_public: Whether file is public
        
        Returns:
            Dictionary with upload result and file metadata
        """
        try:
            # Generate unique file ID and storage path
            file_id = str(uuid.uuid4())
            ext = os.path.splitext(filename)[1]
            storage_path = f"{uploader_id}/{file_id}{ext}"
            
            # Read file content for size calculation
            file_content = file_obj.read()
            file_size = len(file_content)
            checksum = hashlib.sha256(file_content).hexdigest()
            
            # Determine MIME type
            mime_type = self._get_mime_type(filename)
            
            # Reset file pointer for upload
            file_obj.seek(0)
            
            # Upload to cloud storage
            storage_result = self.storage.upload(
                storage_path,
                file_obj,
                metadata={
                    "mime_type": mime_type,
                    "tags": tags or [],
                    "filename": filename,
                }
            )
            
            # Store metadata in PostgreSQL
            access_control = "public" if is_public else "private"
            
            query = """
                INSERT INTO files (
                    file_id, filename, original_name, file_size, file_type,
                    mime_type, storage_path, storage_service, s3_key, s3_bucket,
                    description, tags, uploader_id, is_public, access_control,
                    checksum, indexed_for_search
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) RETURNING file_id, filename, upload_date
            """
            
            params = (
                file_id,
                storage_path.split('/')[-1],  # stored filename
                filename,  # original filename
                file_size,
                os.path.splitext(filename)[1].lstrip('.'),
                mime_type,
                storage_path,
                self.storage_type,
                storage_result.get("s3_key"),  # None if not S3
                storage_result.get("s3_bucket"),  # None if not S3
                description,
                tags or [],
                uploader_id,
                is_public,
                access_control,
                checksum,
                True,  # Mark as indexed
            )
            
            result = self.db.execute_single(query, params)
            
            logger.info(f"âœ… File uploaded: {filename} (ID: {file_id}, Size: {file_size} bytes)")
            
            # Log activity
            self._log_activity(file_id, "upload", uploader_id, f"Uploaded {filename}")
            
            return {
                "status": "success",
                "file_id": file_id,
                "filename": filename,
                "file_size": file_size,
                "checksum": checksum,
                "upload_date": result["upload_date"].isoformat() if result else datetime.utcnow().isoformat(),
                "storage_service": self.storage_type,
            }
        
        except Exception as e:
            logger.error(f"âŒ File upload failed: {e}")
            return {"status": "error", "message": str(e)}
    
    # ==================== FILE DOWNLOAD ====================
    
    def download_file(self, file_id: str, actor_id: str = "system") -> Optional[BinaryIO]:
        """
        Download file from storage
        
        Args:
            file_id: ID of file to download
            actor_id: ID of user downloading
        
        Returns:
            File object or None if error
        """
        try:
            # Get file metadata
            file_info = self.get_file_info(file_id)
            if not file_info:
                logger.error(f"File not found: {file_id}")
                return None
            
            # Check permissions
            if not self._check_access(file_info, actor_id):
                logger.warning(f"Access denied: {actor_id} cannot download {file_id}")
                return None
            
            # Download from storage
            file_content = self.storage.download(file_info["storage_path"])
            
            # Log activity
            self._log_activity(file_id, "download", actor_id, f"Downloaded {file_info['filename']}")
            
            logger.info(f"âœ… File downloaded: {file_info['filename']}")
            return file_content
        
        except Exception as e:
            logger.error(f"âŒ File download failed: {e}")
            return None
    
    # ==================== FILE DELETION ====================
    
    def delete_file(self, file_id: str, actor_id: str = "system") -> bool:
        """
        Delete file from storage and database
        
        Args:
            file_id: ID of file to delete
            actor_id: ID of user deleting
        
        Returns:
            True if successful
        """
        try:
            # Get file metadata
            file_info = self.get_file_info(file_id)
            if not file_info:
                return False
            
            # Check permissions (only owner can delete)
            if file_info["uploader_id"] != actor_id and actor_id != "system":
                logger.warning(f"Delete denied: {actor_id} is not owner of {file_id}")
                return False
            
            # Delete from cloud storage
            self.storage.delete(file_info["storage_path"])
            
            # Delete from database
            query = "DELETE FROM files WHERE file_id = %s"
            self.db.execute_update(query, (file_id,))
            
            # Log activity
            self._log_activity(file_id, "delete", actor_id, f"Deleted {file_info['filename']}")
            
            logger.info(f"âœ… File deleted: {file_info['filename']}")
            return True
        
        except Exception as e:
            logger.error(f"âŒ File deletion failed: {e}")
            return False
    
    # ==================== FILE INFO & METADATA ====================
    
    def get_file_info(self, file_id: str) -> Optional[Dict]:
        """Get file metadata from database"""
        try:
            query = "SELECT * FROM files WHERE file_id = %s"
            return self.db.execute_single(query, (file_id,))
        except Exception as e:
            logger.error(f"Failed to get file info: {e}")
            return None
    
    def update_file_description(self, file_id: str, description: str) -> bool:
        """Update file description"""
        try:
            query = "UPDATE files SET description = %s, updated_at = NOW() WHERE file_id = %s"
            self.db.execute_update(query, (description, file_id))
            logger.info(f"âœ… File description updated: {file_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to update description: {e}")
            return False
    
    def add_tags(self, file_id: str, tags: List[str]) -> bool:
        """Add tags to file"""
        try:
            query = """
                UPDATE files 
                SET tags = array_cat(COALESCE(tags, '{}'), %s), updated_at = NOW()
                WHERE file_id = %s
            """
            self.db.execute_update(query, (tags, file_id))
            logger.info(f"âœ… Tags added to file: {file_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to add tags: {e}")
            return False
    
    # ==================== FILE SEARCH ====================
    
    def search_files(
        self,
        query: str = "",
        user_id: str = None,
        tags: List[str] = None,
        limit: int = 50,
    ) -> List[Dict]:
        """
        Search files by name, description, or tags
        
        Args:
            query: Search query
            user_id: Filter by uploader (None = all accessible files)
            tags: Filter by tags
            limit: Maximum results
        
        Returns:
            List of matching files
        """
        try:
            sql = "SELECT * FROM files WHERE indexed_for_search = TRUE"
            params = []
            
            # Search by filename or description
            if query:
                sql += " AND (filename ILIKE %s OR original_name ILIKE %s OR description ILIKE %s)"
                search_term = f"%{query}%"
                params.extend([search_term, search_term, search_term])
            
            # Filter by user
            if user_id:
                sql += " AND (uploader_id = %s OR access_control IN ('public', 'shared'))"
                params.append(user_id)
            
            # Filter by tags
            if tags:
                sql += " AND tags && %s"
                params.append(tags)
            
            # Add limit
            sql += f" ORDER BY upload_date DESC LIMIT {limit}"
            
            results = self.db.execute_query(sql, tuple(params))
            return results or []
        
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    # ==================== FOLDERS ====================
    
    def create_folder(self, folder_name: str, owner_id: str, parent_id: str = None) -> Optional[Dict]:
        """Create new folder"""
        try:
            folder_id = str(uuid.uuid4())
            
            query = """
                INSERT INTO folders (folder_id, folder_name, owner_id, parent_folder_id)
                VALUES (%s, %s, %s, %s)
                RETURNING folder_id, folder_name, created_at
            """
            
            result = self.db.execute_single(query, (folder_id, folder_name, owner_id, parent_id))
            logger.info(f"âœ… Folder created: {folder_name}")
            return result
        
        except Exception as e:
            logger.error(f"Failed to create folder: {e}")
            return None
    
    def add_file_to_folder(self, file_id: str, folder_id: str) -> bool:
        """Add file to folder"""
        try:
            query = """
                INSERT INTO file_folder_mapping (file_id, folder_id)
                VALUES (%s, %s)
                ON CONFLICT (file_id, folder_id) DO NOTHING
            """
            
            self.db.execute_update(query, (file_id, folder_id))
            logger.info(f"âœ… File added to folder")
            return True
        
        except Exception as e:
            logger.error(f"Failed to add file to folder: {e}")
            return False
    
    def list_folder_contents(self, folder_id: str) -> Dict:
        """List files and subfolders in folder"""
        try:
            # Get subfolders
            folders_query = """
                SELECT folder_id, folder_name, created_at
                FROM folders
                WHERE parent_folder_id = %s
                ORDER BY folder_name
            """
            folders = self.db.execute_query(folders_query, (folder_id,))
            
            # Get files
            files_query = """
                SELECT f.* FROM files f
                JOIN file_folder_mapping fm ON f.file_id = fm.file_id
                WHERE fm.folder_id = %s
                ORDER BY f.filename
            """
            files = self.db.execute_query(files_query, (folder_id,))
            
            return {
                "folders": folders or [],
                "files": files or [],
            }
        
        except Exception as e:
            logger.error(f"Failed to list folder: {e}")
            return {"folders": [], "files": []}
    
    # ==================== FILE SHARING ====================
    
    def share_file(
        self,
        file_id: str,
        owner_id: str,
        shared_with_id: str = None,
        access_level: str = "view",
        expiration_days: int = None,
    ) -> Optional[Dict]:
        """Share file with user or create public link"""
        try:
            share_id = str(uuid.uuid4())
            share_token = hashlib.sha256(f"{file_id}{shared_with_id}{datetime.utcnow()}".encode()).hexdigest()
            
            expiration = None
            if expiration_days:
                from datetime import timedelta
                expiration = datetime.utcnow() + timedelta(days=expiration_days)
            
            query = """
                INSERT INTO file_sharing (
                    share_id, file_id, owner_id, shared_with_id, 
                    access_level, expiration_date, share_token
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING share_id, share_token, created_at
            """
            
            result = self.db.execute_single(
                query,
                (share_id, file_id, owner_id, shared_with_id, access_level, expiration, share_token)
            )
            
            logger.info(f"âœ… File shared: {file_id}")
            return result
        
        except Exception as e:
            logger.error(f"Failed to share file: {e}")
            return None
    
    def get_download_url(self, file_id: str, expires_in: int = 3600) -> str:
        """Get temporary download URL for file"""
        try:
            file_info = self.get_file_info(file_id)
            if not file_info:
                return ""
            
            return self.storage.get_download_url(file_info["storage_path"], expires_in)
        
        except Exception as e:
            logger.error(f"Failed to get download URL: {e}")
            return ""
    
    # ==================== STORAGE QUOTA ====================
    
    def get_storage_usage(self, user_id: str) -> Dict:
        """Get storage usage for user"""
        try:
            query = "SELECT * FROM storage_quota WHERE user_id = %s"
            quota = self.db.execute_single(query, (user_id,))
            
            if quota:
                return {
                    "quota_bytes": quota["quota_bytes"],
                    "used_bytes": quota["used_bytes"],
                    "available_bytes": quota["quota_bytes"] - quota["used_bytes"],
                    "usage_percentage": (quota["used_bytes"] / quota["quota_bytes"] * 100) if quota["quota_bytes"] > 0 else 0,
                    "file_count": quota["file_count"],
                }
            return {}
        
        except Exception as e:
            logger.error(f"Failed to get storage usage: {e}")
            return {}
    
    # ==================== HELPER METHODS ====================
    
    def _get_mime_type(self, filename: str) -> str:
        """Determine MIME type from filename"""
        ext = os.path.splitext(filename)[1].lower()
        mime_types = {
            ".pdf": "application/pdf",
            ".txt": "text/plain",
            ".csv": "text/csv",
            ".json": "application/json",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".doc": "application/msword",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xls": "application/vnd.ms-excel",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".zip": "application/zip",
        }
        return mime_types.get(ext, "application/octet-stream")
    
    def _check_access(self, file_info: Dict, actor_id: str) -> bool:
        """Check if actor has access to file"""
        if actor_id == "system":
            return True
        if file_info["uploader_id"] == actor_id:
            return True
        if file_info["access_control"] == "public":
            return True
        return False
    
    def _log_activity(self, file_id: str, activity_type: str, actor_id: str, details: str):
        """Log file activity for audit trail"""
        try:
            query = """
                INSERT INTO file_activity_log (
                    file_id, activity_type, actor_id, action_details
                ) VALUES (%s, %s, %s, %s)
            """
            self.db.execute_update(query, (file_id, activity_type, actor_id, details))
        except Exception as e:
            logger.warning(f"Failed to log activity: {e}")


# Global file manager instance
_file_manager = None

def init_file_manager(storage_type: str = "s3") -> FileManager:
    """Initialize global file manager"""
    global _file_manager
    _file_manager = FileManager(storage_type)
    return _file_manager

def get_file_manager() -> FileManager:
    """Get global file manager instance"""
    global _file_manager
    if _file_manager is None:
        _file_manager = init_file_manager()
    return _file_manager
