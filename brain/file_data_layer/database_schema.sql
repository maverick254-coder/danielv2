-- PostgreSQL Database Schema for Daniel AI File Storage System
-- Version: 1.0
-- Created: January 2026

-- ============================================================================
-- FILES TABLE - Stores file metadata
-- ============================================================================
CREATE TABLE IF NOT EXISTS files (
    id SERIAL PRIMARY KEY,
    file_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,
    original_name VARCHAR(255) NOT NULL,
    file_size BIGINT NOT NULL,
    file_type VARCHAR(50),
    mime_type VARCHAR(100),
    storage_path TEXT NOT NULL,
    storage_service VARCHAR(50) NOT NULL DEFAULT 's3', -- 's3', 'local', 'azure', 'gcs'
    s3_key VARCHAR(500),
    s3_bucket VARCHAR(255),
    upload_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    modification_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    description TEXT,
    tags TEXT[], -- Array of tags for searching
    uploader_id VARCHAR(100),
    is_public BOOLEAN DEFAULT FALSE,
    access_control VARCHAR(20) DEFAULT 'private', -- 'private', 'shared', 'public'
    checksum VARCHAR(64), -- SHA-256 for integrity
    virus_scan_status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'passed', 'failed'
    indexed_for_search BOOLEAN DEFAULT FALSE,
    extraction_status VARCHAR(20) DEFAULT 'pending', -- for PDF/docx text extraction
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_file_id ON files(file_id);
CREATE INDEX idx_filename ON files(filename);
CREATE INDEX idx_tags ON files USING GIN(tags);
CREATE INDEX idx_upload_date ON files(upload_date);
CREATE INDEX idx_storage_service ON files(storage_service);

-- ============================================================================
-- FOLDERS TABLE - Organize files into folders
-- ============================================================================
CREATE TABLE IF NOT EXISTS folders (
    id SERIAL PRIMARY KEY,
    folder_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    folder_name VARCHAR(255) NOT NULL,
    parent_folder_id UUID REFERENCES folders(folder_id) ON DELETE CASCADE,
    owner_id VARCHAR(100) NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_folder_id ON folders(folder_id);
CREATE INDEX idx_owner_id ON folders(owner_id);
CREATE INDEX idx_parent_folder_id ON folders(parent_folder_id);

-- ============================================================================
-- FILE_FOLDER_MAPPING TABLE - Links files to folders
-- ============================================================================
CREATE TABLE IF NOT EXISTS file_folder_mapping (
    id SERIAL PRIMARY KEY,
    file_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
    folder_id UUID NOT NULL REFERENCES folders(folder_id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(file_id, folder_id)
);

CREATE INDEX idx_file_folder_file_id ON file_folder_mapping(file_id);
CREATE INDEX idx_file_folder_folder_id ON file_folder_mapping(folder_id);

-- ============================================================================
-- CHAT_FILES TABLE - Links files to chat conversations
-- ============================================================================
CREATE TABLE IF NOT EXISTS chat_files (
    id SERIAL PRIMARY KEY,
    chat_id VARCHAR(255) NOT NULL,
    file_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
    message_id VARCHAR(255),
    context TEXT, -- How the file was used in the conversation
    attached_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_chat_files_chat_id ON chat_files(chat_id);
CREATE INDEX idx_chat_files_file_id ON chat_files(file_id);

-- ============================================================================
-- FILE_SHARING TABLE - Manage file access and sharing
-- ============================================================================
CREATE TABLE IF NOT EXISTS file_sharing (
    id SERIAL PRIMARY KEY,
    share_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
    owner_id VARCHAR(100) NOT NULL,
    shared_with_id VARCHAR(100), -- NULL for public link
    access_level VARCHAR(20) DEFAULT 'view', -- 'view', 'download', 'edit'
    expiration_date TIMESTAMP WITH TIME ZONE,
    share_token VARCHAR(255) UNIQUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_share_id ON file_sharing(share_id);
CREATE INDEX idx_file_sharing_file_id ON file_sharing(file_id);
CREATE INDEX idx_share_token ON file_sharing(share_token);

-- ============================================================================
-- FILE_VERSIONS TABLE - Track file versions for rollback
-- ============================================================================
CREATE TABLE IF NOT EXISTS file_versions (
    id SERIAL PRIMARY KEY,
    version_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
    version_number INTEGER DEFAULT 1,
    s3_key VARCHAR(500),
    file_size BIGINT,
    checksum VARCHAR(64),
    created_by VARCHAR(100),
    version_comment TEXT,
    is_current BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_file_versions_file_id ON file_versions(file_id);
CREATE INDEX idx_version_id ON file_versions(version_id);

-- ============================================================================
-- FILE_METADATA TABLE - Extended metadata from extraction
-- ============================================================================
CREATE TABLE IF NOT EXISTS file_metadata (
    id SERIAL PRIMARY KEY,
    file_id UUID NOT NULL UNIQUE REFERENCES files(file_id) ON DELETE CASCADE,
    extracted_text TEXT, -- Full text from PDF/docx/images (OCR)
    word_count INTEGER,
    page_count INTEGER,
    language VARCHAR(20),
    contains_images BOOLEAN,
    image_count INTEGER,
    contains_tables BOOLEAN,
    table_count INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_file_metadata_file_id ON file_metadata(file_id);

-- ============================================================================
-- FILE_ACTIVITY_LOG TABLE - Audit trail for compliance
-- ============================================================================
CREATE TABLE IF NOT EXISTS file_activity_log (
    id SERIAL PRIMARY KEY,
    file_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
    activity_type VARCHAR(50) NOT NULL, -- 'upload', 'download', 'view', 'share', 'delete', 'modify'
    actor_id VARCHAR(100),
    action_details TEXT,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_activity_log_file_id ON file_activity_log(file_id);
CREATE INDEX idx_activity_log_actor_id ON file_activity_log(actor_id);
CREATE INDEX idx_activity_log_created_at ON file_activity_log(created_at);

-- ============================================================================
-- STORAGE_QUOTA TABLE - Track storage usage per user
-- ============================================================================
CREATE TABLE IF NOT EXISTS storage_quota (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(100) UNIQUE NOT NULL,
    quota_bytes BIGINT DEFAULT 10737418240, -- 10GB default
    used_bytes BIGINT DEFAULT 0,
    file_count INTEGER DEFAULT 0,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_storage_quota_user_id ON storage_quota(user_id);

-- ============================================================================
-- CREATE ENUMS
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'file_status') THEN
        CREATE TYPE file_status AS ENUM (
            'uploading',
            'processing',
            'ready',
            'archived',
            'deleted'
        );
    END IF;
END$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'access_level_enum') THEN
        CREATE TYPE access_level_enum AS ENUM (
            'private',
            'shared',
            'public'
        );
    END IF;
END$$;

-- ============================================================================
-- FUNCTIONS
-- ============================================================================

-- Update modification_date on file update
CREATE OR REPLACE FUNCTION update_file_modification_date()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_file_modified
BEFORE UPDATE ON files
FOR EACH ROW
EXECUTE FUNCTION update_file_modification_date();

-- Auto-update storage quota when files are uploaded
CREATE OR REPLACE FUNCTION update_storage_quota_on_upload()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO storage_quota (user_id, used_bytes, file_count)
    VALUES (NEW.uploader_id, NEW.file_size, 1)
    ON CONFLICT (user_id) DO UPDATE SET
        used_bytes = storage_quota.used_bytes + NEW.file_size,
        file_count = storage_quota.file_count + 1,
        updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_quota_upload
AFTER INSERT ON files
FOR EACH ROW
EXECUTE FUNCTION update_storage_quota_on_upload();

-- ============================================================================
-- VIEWS
-- ============================================================================

-- View for file listing with metadata
CREATE OR REPLACE VIEW v_files_with_metadata AS
SELECT
    f.file_id,
    f.filename,
    f.original_name,
    f.file_size,
    f.file_type,
    f.upload_date,
    f.description,
    f.tags,
    f.access_control,
    f.uploader_id,
    fm.extracted_text,
    fm.word_count,
    fm.page_count
FROM files f
LEFT JOIN file_metadata fm ON f.file_id = fm.file_id;

-- View for active file sharing
CREATE OR REPLACE VIEW v_active_shares AS
SELECT
    fs.*,
    f.filename,
    f.file_size,
    f.file_type
FROM file_sharing fs
JOIN files f ON fs.file_id = f.file_id
WHERE fs.expiration_date IS NULL OR fs.expiration_date > CURRENT_TIMESTAMP;

-- View for storage usage summary
CREATE OR REPLACE VIEW v_storage_summary AS
SELECT
    user_id,
    quota_bytes,
    used_bytes,
    ROUND((used_bytes::FLOAT / quota_bytes * 100)::NUMERIC, 2) AS usage_percentage,
    file_count,
    (quota_bytes - used_bytes) AS available_bytes
FROM storage_quota;

-- ============================================================================
-- SAMPLE DATA (Optional - for testing)
-- ============================================================================

-- Insert sample user quota
-- INSERT INTO storage_quota (user_id, quota_bytes) VALUES ('default_user', 10737418240);
