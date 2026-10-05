# brain/file_routes.py
"""
Flask API Routes for File Management
Provides endpoints for upload, download, delete, search, and sharing
"""

import os
import logging
import hashlib
import tempfile
from pathlib import Path
from flask import Blueprint, request, jsonify, send_file
from werkzeug.utils import secure_filename
from typing import Dict

from brain.file_data_layer.file_manager import get_file_manager

logger = logging.getLogger(__name__)

# Temporary chunk storage for resumable uploads
CHUNK_STORAGE = Path(tempfile.gettempdir()) / "daniel_ai_chunks"
CHUNK_STORAGE.mkdir(exist_ok=True)

# Create blueprint
file_bp = Blueprint("files", __name__, url_prefix="/api/files")

# Configuration
ALLOWED_EXTENSIONS = {
    "txt", "pdf", "csv", "json", "xml",
    "jpg", "jpeg", "png", "gif", "bmp", "svg",
    "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "zip", "rar", "7z", "tar", "gz",
    "mp3", "mp4", "avi", "mov", "mkv",
    "py", "js", "java", "cpp", "c", "go", "rs",
}
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB


def allowed_file(filename: str) -> bool:
    """Check if file extension is allowed"""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ============================================================================
# UPLOAD ENDPOINT
# ============================================================================

# ============================================================================
# BATCH FOLDER UPLOAD (with progress tracking)  - MUST COME BEFORE /upload
# ============================================================================

@file_bp.route("/upload/batch", methods=["POST"])
def upload_batch():
    """
    Upload folder with multiple files and return per-file status
    Handles timeouts gracefully with partial success
    
    Form data:
        - file(s): Multiple files to upload (required)
        - folder_name: Name of folder being uploaded (optional)
        - preserve_structure: Keep folder structure (optional, default: true)
    
    Returns:
        JSON with per-file status and summary
    """
    try:
        if "file" not in request.files:
            return jsonify({"status": "error", "message": "No files provided"}), 400
        
        files = request.files.getlist("file")
        folder_name = request.form.get("folder_name", "uploaded_folder")
        preserve_structure = request.form.get("preserve_structure", "true").lower() == "true"
        user_id = request.form.get("user_id", "default_user")
        
        file_manager = get_file_manager()
        uploaded = []
        failed = []
        skipped = 0
        
        # Process files with error recovery
        for idx, file in enumerate(files):
            if file.filename == "":
                skipped += 1
                continue
            
            try:
                # Quick validation
                if not allowed_file(file.filename):
                    failed.append({
                        "filename": file.filename,
                        "error": "File type not allowed"
                    })
                    continue
                
                file.seek(0, os.SEEK_END)
                file_size = file.tell()
                file.seek(0)
                
                if file_size > MAX_FILE_SIZE:
                    failed.append({
                        "filename": file.filename,
                        "error": f"File too large ({file_size / 1024 / 1024:.1f}MB)"
                    })
                    continue
                
                # Build filename with optional folder structure
                filename = file.filename
                if preserve_structure and "/" in filename:
                    # Preserve relative path
                    filename = "/".join(secure_filename(p) for p in filename.split("/"))
                else:
                    filename = secure_filename(filename)
                    if preserve_structure:
                        filename = f"{folder_name}/{filename}"
                
                # Upload with error recovery
                result = file_manager.upload_file(
                    file,
                    filename,
                    tags=[folder_name],
                    uploader_id=user_id,
                    is_public=False
                )
                
                uploaded.append({
                    "file_id": result.get("file_id"),
                    "filename": filename,
                    "size": file_size
                })
                logger.info(f"âœ… Batch upload: {filename}")
                
            except Exception as e:
                failed.append({
                    "filename": file.filename,
                    "error": str(e)[:100]  # Truncate error message
                })
                logger.error(f"Batch upload error: {file.filename}: {e}")
                continue
        
        # Build response
        total = len(files)
        success_rate = (len(uploaded) / total * 100) if total > 0 else 0
        
        return jsonify({
            "status": "success" if len(uploaded) == total else "partial",
            "summary": {
                "total_files": total,
                "uploaded": len(uploaded),
                "failed": len(failed),
                "skipped": skipped,
                "success_rate": f"{success_rate:.1f}%"
            },
            "folder_name": folder_name,
            "uploaded_files": uploaded,
            "failed_files": failed[:10]  # Limit error list
        }), 201 if len(uploaded) > 0 else 400
        
    except Exception as e:
        logger.error(f"âŒ Batch upload error: {e}")
        return jsonify({
            "status": "error",
            "message": "Batch upload failed",
            "error": str(e)[:100]
        }), 500


# ============================================================================
# CHUNKED UPLOAD (resumable, for files >2GB or unreliable networks)
# ============================================================================

@file_bp.route("/upload-chunk/init", methods=["POST"])
def init_chunked_upload():
    """
    Initialize a chunked upload session
    
    JSON body:
        - filename: Name of file being uploaded
        - file_size: Total file size in bytes
        - chunk_size: Size of each chunk in bytes (default: 5MB)
    
    Returns:
        upload_id and chunk_size for subsequent /chunk/upload calls
    """
    try:
        data = request.get_json()
        filename = data.get("filename")
        file_size = data.get("file_size", 0)
        chunk_size = data.get("chunk_size", 5 * 1024 * 1024)  # 5MB default
        
        if not filename or file_size <= 0:
            return jsonify({"status": "error", "message": "Invalid filename or file_size"}), 400
        
        # Generate upload ID
        import uuid
        upload_id = str(uuid.uuid4())
        
        # Create upload session
        session_dir = CHUNK_STORAGE / upload_id
        session_dir.mkdir(exist_ok=True)
        
        # Store metadata
        metadata = {
            "filename": secure_filename(filename),
            "file_size": file_size,
            "chunk_size": chunk_size,
            "chunks_received": []
        }
        
        import json
        with open(session_dir / "metadata.json", "w") as f:
            json.dump(metadata, f)
        
        logger.info(f"âœ… Chunked upload initialized: {upload_id}")
        
        return jsonify({
            "status": "success",
            "upload_id": upload_id,
            "chunk_size": chunk_size,
            "total_chunks": (file_size + chunk_size - 1) // chunk_size
        }), 201
        
    except Exception as e:
        logger.error(f"âŒ Chunk init error: {e}")
        return jsonify({"status": "error", "message": str(e)[:100]}), 500


@file_bp.route("/upload-chunk/data", methods=["POST"])
def upload_chunk():
    """
    Upload a file chunk (can be called multiple times for same upload_id)
    
    Form data:
        - upload_id: Upload session ID from /chunk/init
        - chunk_index: Index of this chunk (0-based)
        - chunk_data: The chunk data (binary)
    
    Returns:
        Status and received chunks count
    """
    try:
        if "chunk_data" not in request.files:
            return jsonify({"status": "error", "message": "No chunk data"}), 400
        
        upload_id = request.form.get("upload_id")
        chunk_index = int(request.form.get("chunk_index", -1))
        chunk_data = request.files["chunk_data"]
        
        if not upload_id or chunk_index < 0:
            return jsonify({"status": "error", "message": "Invalid upload_id or chunk_index"}), 400
        
        # Get session
        session_dir = CHUNK_STORAGE / upload_id
        if not session_dir.exists():
            return jsonify({"status": "error", "message": "Upload session not found"}), 404
        
        # Save chunk
        chunk_path = session_dir / f"chunk_{chunk_index}.bin"
        chunk_data.save(str(chunk_path))
        
        # Update metadata
        import json
        metadata_path = session_dir / "metadata.json"
        with open(metadata_path, "r") as f:
            metadata = json.load(f)
        
        if chunk_index not in metadata["chunks_received"]:
            metadata["chunks_received"].append(chunk_index)
            metadata["chunks_received"].sort()
        
        with open(metadata_path, "w") as f:
            json.dump(metadata, f)
        
        total_chunks = metadata.get("total_chunks", (metadata["file_size"] + metadata["chunk_size"] - 1) // metadata["chunk_size"])
        
        logger.info(f"âœ… Chunk received: {upload_id} [{chunk_index}/{total_chunks}]")
        
        return jsonify({
            "status": "success",
            "upload_id": upload_id,
            "chunk_index": chunk_index,
            "chunks_received": len(metadata["chunks_received"]),
            "total_chunks": total_chunks
        }), 200
        
    except Exception as e:
        logger.error(f"âŒ Chunk upload error: {e}")
        return jsonify({"status": "error", "message": str(e)[:100]}), 500


@file_bp.route("/upload-chunk/complete", methods=["POST"])
def complete_chunked_upload():
    """
    Complete a chunked upload (assembles chunks and stores file)
    
    JSON body:
        - upload_id: Upload session ID
        - user_id: User ID (optional)
        - tags: Comma-separated tags (optional)
    
    Returns:
        File ID and storage info
    """
    try:
        data = request.get_json()
        upload_id = data.get("upload_id")
        user_id = data.get("user_id", "default_user")
        tags = data.get("tags", "").split(",") if data.get("tags") else []
        tags = [t.strip() for t in tags if t.strip()]
        
        if not upload_id:
            return jsonify({"status": "error", "message": "Missing upload_id"}), 400
        
        # Get session
        session_dir = CHUNK_STORAGE / upload_id
        if not session_dir.exists():
            return jsonify({"status": "error", "message": "Upload session not found"}), 404
        
        # Load metadata
        import json
        metadata_path = session_dir / "metadata.json"
        with open(metadata_path, "r") as f:
            metadata = json.load(f)
        
        total_chunks = (metadata["file_size"] + metadata["chunk_size"] - 1) // metadata["chunk_size"]
        
        # Verify all chunks received
        if len(metadata["chunks_received"]) != total_chunks:
            return jsonify({
                "status": "error",
                "message": f"Incomplete upload: {len(metadata['chunks_received'])}/{total_chunks} chunks",
                "missing_chunks": [i for i in range(total_chunks) if i not in metadata["chunks_received"]]
            }), 400
        
        # Assemble chunks
        assembled_path = session_dir / "assembled_file"
        with open(assembled_path, "wb") as output:
            for chunk_index in range(total_chunks):
                chunk_path = session_dir / f"chunk_{chunk_index}.bin"
                with open(chunk_path, "rb") as chunk:
                    output.write(chunk.read())
        
        # Verify file size
        actual_size = assembled_path.stat().st_size
        if actual_size != metadata["file_size"]:
            return jsonify({
                "status": "error",
                "message": f"Size mismatch: {actual_size} vs {metadata['file_size']}"
            }), 400
        
        # Upload to storage
        file_manager = get_file_manager()
        with open(assembled_path, "rb") as f:
            result = file_manager.upload_file(
                f,
                metadata["filename"],
                tags=tags,
                uploader_id=user_id,
                is_public=False
            )
        
        # Cleanup session
        import shutil
        shutil.rmtree(session_dir, ignore_errors=True)
        
        logger.info(f"âœ… Chunked upload complete: {metadata['filename']} ({metadata['file_size']} bytes)")
        
        return jsonify({
            "status": "success",
            "file_id": result.get("file_id"),
            "filename": metadata["filename"],
            "file_size": metadata["file_size"],
            "chunks_assembled": total_chunks
        }), 201
        
    except Exception as e:
        logger.error(f"âŒ Chunk complete error: {e}")
        return jsonify({"status": "error", "message": str(e)[:100]}), 500


@file_bp.route("/upload-chunk/status/<upload_id>", methods=["GET"])
def get_chunk_status(upload_id: str):
    """Get progress of a chunked upload"""
    try:
        session_dir = CHUNK_STORAGE / upload_id
        if not session_dir.exists():
            return jsonify({"status": "error", "message": "Upload session not found"}), 404
        
        import json
        metadata_path = session_dir / "metadata.json"
        with open(metadata_path, "r") as f:
            metadata = json.load(f)
        
        total_chunks = (metadata["file_size"] + metadata["chunk_size"] - 1) // metadata["chunk_size"]
        received = len(metadata["chunks_received"])
        
        return jsonify({
            "status": "in_progress",
            "upload_id": upload_id,
            "filename": metadata["filename"],
            "file_size": metadata["file_size"],
            "chunk_size": metadata["chunk_size"],
            "chunks_received": received,
            "total_chunks": total_chunks,
            "progress_percent": (received / total_chunks * 100) if total_chunks > 0 else 0,
            "missing_chunks": [i for i in range(total_chunks) if i not in metadata["chunks_received"]]
        }), 200
        
    except Exception as e:
        logger.error(f"âŒ Chunk status error: {e}")
        return jsonify({"status": "error", "message": str(e)[:100]}), 500


@file_bp.route("/upload-chunk/cancel/<upload_id>", methods=["DELETE"])
def cancel_chunked_upload(upload_id: str):
    """Cancel and cleanup a chunked upload session"""
    try:
        session_dir = CHUNK_STORAGE / upload_id
        if not session_dir.exists():
            return jsonify({"status": "error", "message": "Upload session not found"}), 404
        
        import shutil
        shutil.rmtree(session_dir, ignore_errors=True)
        
        logger.info(f"âœ… Chunked upload cancelled: {upload_id}")
        
        return jsonify({"status": "success", "message": "Upload cancelled"}), 200
        
    except Exception as e:
        logger.error(f"âŒ Chunk cancel error: {e}")
        return jsonify({"status": "error", "message": str(e)[:100]}), 500


# ============================================================================
# UPLOAD ENDPOINT (single or multiple files)
# ============================================================================

@file_bp.route("/upload", methods=["POST"])
def upload_file():
    """
    Upload single or multiple files (folder support)
    
    Form data:
        - file(s): Single file or multiple files for folder upload (required)
        - description: File description (optional, single file only)
        - tags: Comma-separated tags (optional)
        - is_public: Whether file is public (optional, default: false)
        - folder_path: Preserve folder structure (optional, default: false)
    
    Returns:
        JSON with upload result(s)
    """
    try:
        # Check if file(s) are present
        if "file" not in request.files:
            return jsonify({"status": "error", "message": "No file provided"}), 400
        
        files = request.files.getlist("file")
        if not files or all(f.filename == "" for f in files):
            return jsonify({"status": "error", "message": "No file selected"}), 400
        
        # Get metadata from request
        description = request.form.get("description", "")
        tags = request.form.get("tags", "").split(",") if request.form.get("tags") else []
        tags = [t.strip() for t in tags if t.strip()]
        is_public = request.form.get("is_public", "false").lower() == "true"
        user_id = request.form.get("user_id", "default_user")
        preserve_folder = request.form.get("folder_path", "false").lower() == "true"
        
        file_manager = get_file_manager()
        results = []
        errors = []
        
        # Process each file
        for file in files:
            if file.filename == "":
                continue
            
            # Validate file
            if not allowed_file(file.filename):
                errors.append({
                    "filename": file.filename,
                    "error": f"File type not allowed"
                })
                continue
            
            # Check file size
            file.seek(0, os.SEEK_END)
            file_size = file.tell()
            file.seek(0)
            
            if file_size > MAX_FILE_SIZE:
                errors.append({
                    "filename": file.filename,
                    "error": f"File too large (max {MAX_FILE_SIZE / 1024 / 1024:.0f}MB)"
                })
                continue
            
            # Secure filename (preserve folder structure if requested)
            filename = file.filename
            if preserve_folder:
                # Keep relative path structure, but sanitize
                filename = "/".join(secure_filename(part) for part in filename.split("/"))
            else:
                filename = secure_filename(filename)
            
            # Upload file
            try:
                result = file_manager.upload_file(
                    file,
                    filename,
                    description=description if len(files) == 1 else "",
                    tags=tags,
                    uploader_id=user_id,
                    is_public=is_public,
                )
                results.append(result)
                logger.info(f"âœ… File uploaded: {filename}")
            except Exception as e:
                errors.append({
                    "filename": filename,
                    "error": str(e)
                })
                logger.error(f"Upload failed for {filename}: {e}")
        
        # Return results
        if results and not errors:
            # All files uploaded successfully
            if len(files) == 1:
                return jsonify(results[0]), 201
            else:
                return jsonify({
                    "status": "success",
                    "message": f"Uploaded {len(results)} files",
                    "files": results
                }), 201
        elif results and errors:
            # Partial success
            return jsonify({
                "status": "partial",
                "message": f"Uploaded {len(results)} of {len(files)} files",
                "successful": results,
                "failed": errors
            }), 207
        else:
            # All failed
            return jsonify({
                "status": "error",
                "message": f"Failed to upload {len(errors)} files",
                "errors": errors
            }), 400
    
    except Exception as e:
        logger.error(f"âŒ Upload endpoint error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# DOWNLOAD ENDPOINT
# ============================================================================

@file_bp.route("/download/<file_id>", methods=["GET"])
def download_file(file_id: str):
    """
    Download file from storage
    
    URL params:
        - file_id: File ID to download
    
    Returns:
        File content
    """
    try:
        user_id = request.args.get("user_id", "default_user")
        
        file_manager = get_file_manager()
        file_obj = file_manager.download_file(file_id, user_id)
        
        if not file_obj:
            return jsonify({"status": "error", "message": "File not found or access denied"}), 404
        
        # Get file info for proper headers
        file_info = file_manager.get_file_info(file_id)
        
        logger.info(f"âœ… File downloaded via API: {file_info['original_name']}")
        
        return send_file(
            file_obj,
            download_name=file_info["original_name"],
            as_attachment=True,
            mimetype=file_info.get("mime_type", "application/octet-stream"),
        )
    
    except Exception as e:
        logger.error(f"âŒ Download endpoint error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# DELETE ENDPOINT
# ============================================================================

@file_bp.route("/delete/<file_id>", methods=["DELETE"])
def delete_file(file_id: str):
    """
    Delete file from storage
    
    URL params:
        - file_id: File ID to delete
    
    Returns:
        JSON confirmation
    """
    try:
        user_id = request.args.get("user_id", "default_user")
        
        file_manager = get_file_manager()
        success = file_manager.delete_file(file_id, user_id)
        
        if success:
            logger.info(f"âœ… File deleted via API: {file_id}")
            return jsonify({"status": "success", "message": "File deleted"}), 200
        else:
            return jsonify({"status": "error", "message": "File not found or access denied"}), 404
    
    except Exception as e:
        logger.error(f"âŒ Delete endpoint error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# FILE INFO ENDPOINT
# ============================================================================

@file_bp.route("/info/<file_id>", methods=["GET"])
def get_file_info(file_id: str):
    """
    Get file metadata
    
    URL params:
        - file_id: File ID
    
    Returns:
        JSON with file metadata
    """
    try:
        user_id = request.args.get("user_id", "default_user")
        
        file_manager = get_file_manager()
        file_info = file_manager.get_file_info(file_id)
        
        if not file_info:
            return jsonify({"status": "error", "message": "File not found"}), 404
        
        # Convert to JSON-serializable
        file_data = dict(file_info)
        if "upload_date" in file_data and hasattr(file_data["upload_date"], "isoformat"):
            file_data["upload_date"] = file_data["upload_date"].isoformat()
        
        logger.info(f"âœ… File info retrieved: {file_id}")
        return jsonify({"status": "success", "file": file_data}), 200
    
    except Exception as e:
        logger.error(f"âŒ File info endpoint error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# SEARCH ENDPOINT
# ============================================================================

@file_bp.route("/search", methods=["GET"])
def search_files():
    """
    Search files
    
    Query params:
        - q: Search query
        - tags: Comma-separated tags
        - user_id: Filter by user
        - limit: Max results (default: 50)
    
    Returns:
        JSON list of matching files
    """
    try:
        query = request.args.get("q", "")
        user_id = request.args.get("user_id", "default_user")
        tags = request.args.get("tags", "").split(",") if request.args.get("tags") else None
        limit = int(request.args.get("limit", "50"))
        
        file_manager = get_file_manager()
        results = file_manager.search_files(
            query=query,
            user_id=user_id,
            tags=tags,
            limit=limit,
        )
        
        # Convert to JSON-serializable
        files = []
        for f in results:
            file_data = dict(f)
            if "upload_date" in file_data and hasattr(file_data["upload_date"], "isoformat"):
                file_data["upload_date"] = file_data["upload_date"].isoformat()
            files.append(file_data)
        
        logger.info(f"âœ… Search completed: {len(files)} files found")
        return jsonify({
            "status": "success",
            "count": len(files),
            "files": files,
        }), 200
    
    except Exception as e:
        logger.error(f"âŒ Search endpoint error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# FOLDER ENDPOINTS
# ============================================================================

@file_bp.route("/folders", methods=["POST"])
def create_folder():
    """Create new folder"""
    try:
        data = request.get_json()
        folder_name = data.get("folder_name")
        user_id = data.get("user_id", "default_user")
        parent_id = data.get("parent_id")
        
        if not folder_name:
            return jsonify({"status": "error", "message": "Folder name required"}), 400
        
        file_manager = get_file_manager()
        result = file_manager.create_folder(folder_name, user_id, parent_id)
        
        if result:
            logger.info(f"âœ… Folder created: {folder_name}")
            return jsonify({"status": "success", "folder": dict(result)}), 201
        else:
            return jsonify({"status": "error", "message": "Failed to create folder"}), 500
    
    except Exception as e:
        logger.error(f"âŒ Create folder error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@file_bp.route("/folders/<folder_id>/files", methods=["POST"])
def add_file_to_folder(folder_id: str):
    """Add file to folder"""
    try:
        data = request.get_json()
        file_id = data.get("file_id")
        
        if not file_id:
            return jsonify({"status": "error", "message": "File ID required"}), 400
        
        file_manager = get_file_manager()
        success = file_manager.add_file_to_folder(file_id, folder_id)
        
        if success:
            logger.info(f"âœ… File added to folder")
            return jsonify({"status": "success"}), 200
        else:
            return jsonify({"status": "error", "message": "Failed to add file"}), 500
    
    except Exception as e:
        logger.error(f"âŒ Add file to folder error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@file_bp.route("/folders/<folder_id>", methods=["GET"])
def list_folder_contents(folder_id: str):
    """List files and folders in directory"""
    try:
        file_manager = get_file_manager()
        contents = file_manager.list_folder_contents(folder_id)
        
        # Convert to JSON-serializable
        for f in contents["files"]:
            if "upload_date" in f and hasattr(f["upload_date"], "isoformat"):
                f["upload_date"] = f["upload_date"].isoformat()
        
        logger.info(f"âœ… Folder contents listed")
        return jsonify({"status": "success", "contents": contents}), 200
    
    except Exception as e:
        logger.error(f"âŒ List folder error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# FILE SHARING ENDPOINTS
# ============================================================================

@file_bp.route("/share/<file_id>", methods=["POST"])
def share_file(file_id: str):
    """Share file with user or generate public link"""
    try:
        data = request.get_json()
        owner_id = data.get("owner_id", "default_user")
        shared_with_id = data.get("shared_with_id")  # None for public
        access_level = data.get("access_level", "view")
        expiration_days = data.get("expiration_days")
        
        file_manager = get_file_manager()
        result = file_manager.share_file(
            file_id,
            owner_id,
            shared_with_id,
            access_level,
            expiration_days,
        )
        
        if result:
            logger.info(f"âœ… File shared: {file_id}")
            result_dict = dict(result)
            if "created_at" in result_dict and hasattr(result_dict["created_at"], "isoformat"):
                result_dict["created_at"] = result_dict["created_at"].isoformat()
            return jsonify({"status": "success", "share": result_dict}), 201
        else:
            return jsonify({"status": "error", "message": "Failed to share file"}), 500
    
    except Exception as e:
        logger.error(f"âŒ Share file error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@file_bp.route("/share/<file_id>/url", methods=["GET"])
def get_download_url(file_id: str):
    """Get temporary download URL for file"""
    try:
        expires_in = int(request.args.get("expires_in", "3600"))
        
        file_manager = get_file_manager()
        url = file_manager.get_download_url(file_id, expires_in)
        
        if url:
            logger.info(f"âœ… Download URL generated: {file_id}")
            return jsonify({"status": "success", "url": url}), 200
        else:
            return jsonify({"status": "error", "message": "Failed to generate URL"}), 500
    
    except Exception as e:
        logger.error(f"âŒ Get URL error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# STORAGE QUOTA ENDPOINT
# ============================================================================

@file_bp.route("/quota", methods=["GET"])
def get_storage_quota():
    """Get storage usage for user"""
    try:
        user_id = request.args.get("user_id", "default_user")
        
        file_manager = get_file_manager()
        usage = file_manager.get_storage_usage(user_id)
        
        logger.info(f"âœ… Storage quota retrieved for {user_id}")
        return jsonify({"status": "success", "quota": usage}), 200
    
    except Exception as e:
        logger.error(f"âŒ Get quota error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# HEALTH CHECK ENDPOINT
# ============================================================================

@file_bp.route("/health", methods=["GET"])
def health_check():
    """Health check for file service"""
    try:
        file_manager = get_file_manager()
        
        # Check database
        db_health = file_manager.db.health_check()
        
        # Check storage (basic check)
        storage_health = True
        
        if db_health and storage_health:
            return jsonify({
                "status": "healthy",
                "database": "ok",
                "storage": "ok",
            }), 200
        else:
            return jsonify({
                "status": "unhealthy",
                "database": "ok" if db_health else "error",
                "storage": "ok" if storage_health else "error",
            }), 503
    
    except Exception as e:
        logger.error(f"âŒ Health check error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500
