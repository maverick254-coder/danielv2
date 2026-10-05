# Daniel AI Configuration

import os

# Planner settings
PLANNER_ENABLED = True          # Set to True to use planning (requires ~6GB VRAM); False = direct Qwen answers
PLANNER_MODEL = "deepseek-r1:8b"         # Primary reasoning/planning model (DeepSeek R1 8B)
PLANNER_FALLBACK = "qwen2.5:3b"  # Fallback conversation model
PLANNER_TEMPERATURE = 0.3        # Planning creativity (lower = more deterministic)

# Chat/Response settings
CHAT_MODEL = "qwen2.5:3b"   # Main conversation model
CHAT_TEMPERATURE = 0.6           # Response creativity
MAX_RESPONSE_TOKENS = 512        # Limit response length
OLLAMA_TIMEOUT_SEC = int(os.getenv("OLLAMA_TIMEOUT_SEC", "60"))
TEMP_CONVERSATIONAL = float(os.getenv("TEMP_CONVERSATIONAL", "0.7"))
TEMP_FACTUAL = float(os.getenv("TEMP_FACTUAL", "0.2"))
TEMP_PLANNING = float(os.getenv("TEMP_PLANNING", "0.1"))
TEMP_CREATIVE = float(os.getenv("TEMP_CREATIVE", "0.9"))

# Memory settings
MEMORY_EPISODIC_LIMIT = 500      # Max episodic memory items
MEMORY_SEMANTIC_TOPK = 5         # Top-K semantic matches to retrieve

# Audio settings
AUDIO_RECORDING_DURATION = 5     # Seconds to record voice input
AUDIO_SAMPLE_RATE = 16000        # Sampling rate (Hz)
WHISPER_MODEL = "base"           # Whisper ASR model size
WHISPER_USE_CUDA = True          # Use GPU for Whisper if available

# TTS settings
TTS_MODEL = "xtts_v2"            # Text-to-speech model
TTS_LANGUAGE = "en"              # Default language
SPEAKER_VOICE_PATH = "data/Elevenlabs.mp3"  # Custom speaker voice (optional)

# Debug settings
DEBUG_MODE = False               # Enable verbose logging
DRY_RUN = False                  # Log actions without executing
LOG_LEVEL = "INFO"               # Logging level: DEBUG, INFO, WARNING, ERROR

# Advanced features
CHAIN_OF_THOUGHT = True          # Show step-by-step reasoning in responses
PROACTIVE_REMINDERS = True       # Check reminders automatically
FILE_OPERATIONS_ENABLED = True   # Allow file read/write operations
MORNING_BRIEFING_TIME = os.getenv("MORNING_BRIEFING_TIME", "08:00")
BRIEFING_CHECK_INTERVAL_SEC = int(os.getenv("BRIEFING_CHECK_INTERVAL_SEC", "30"))

# User-facing fallback messages
OLLAMA_UNAVAILABLE_MESSAGE = "I'm running in limited mode right now — I can still help but some capabilities are offline."
PLANNER_UNAVAILABLE_MESSAGE = "Planning mode is offline. I'll handle this directly."
WEB_SEARCH_FAILED_MESSAGE = "I couldn't reach the web for that. Here's what I know from memory."
VOICE_STT_TIMEOUT_MESSAGE = "I didn't catch that — could you repeat?"

# Minimum GPU memory required for models (MB)
DEEPSEEK_MIN_VRAM_MB = int(os.getenv("DEEPSEEK_MIN_VRAM_MB", "6000"))
QWEN_MIN_VRAM_MB = int(os.getenv("QWEN_MIN_VRAM_MB", "2500"))
# ============================================================================
# DATABASE CONFIGURATION (PostgreSQL)
# ============================================================================

# PostgreSQL Connection Settings
DB_HOST = os.getenv("DB_HOST", "localhost")              # Database host
DB_PORT = int(os.getenv("DB_PORT", "5432"))              # Database port
DB_NAME = os.getenv("DB_NAME", "daniel_ai")              # Database name
DB_USER = os.getenv("DB_USER", "daniel_user")            # Database user
DB_PASSWORD = os.getenv("DB_PASSWORD", "secure_password") # Database password
DB_POOL_MIN = 2                  # Minimum connection pool size
DB_POOL_MAX = 10                 # Maximum connection pool size
DB_TIMEOUT = 30                  # Database operation timeout (seconds)

# ============================================================================
# FILE STORAGE CONFIGURATION
# ============================================================================

# Storage Service Type: 's3', 'azure', or 'local'
STORAGE_SERVICE = os.getenv("STORAGE_SERVICE", "s3")

# AWS S3 Configuration
AWS_S3_BUCKET = os.getenv("AWS_S3_BUCKET", "daniel-ai-files")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")

# Azure Blob Storage Configuration
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_CONTAINER_NAME = os.getenv("AZURE_CONTAINER_NAME", "daniel-ai-files")

# Google Cloud Storage Configuration (for future)
GCS_PROJECT_ID = os.getenv("GCS_PROJECT_ID")
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME", "daniel-ai-files")
GCS_CREDENTIALS_PATH = os.getenv("GCS_CREDENTIALS_PATH")

# Local Storage Configuration (development/testing)
LOCAL_STORAGE_PATH = os.getenv("LOCAL_STORAGE_PATH", "data/uploads")

# File Upload Settings
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB
ALLOWED_FILE_EXTENSIONS = {
    "txt", "pdf", "csv", "json", "xml",
    "jpg", "jpeg", "png", "gif", "bmp", "svg",
    "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "zip", "rar", "7z", "tar", "gz",
    "mp3", "mp4", "avi", "mov", "mkv",
    "py", "js", "java", "cpp", "c", "go", "rs",
}

# Storage Quota Settings (per user)
DEFAULT_STORAGE_QUOTA = 10 * 1024 * 1024 * 1024  # 10GB per user
STORAGE_QUOTA_WARNING_THRESHOLD = 0.9  # Warn at 90% usage

# File Versioning
ENABLE_FILE_VERSIONING = True    # Keep version history
MAX_FILE_VERSIONS = 10           # Keep last N versions

# File Sharing
FILE_SHARING_EXPIRY_DAYS = 30    # Default expiry for shared links
ENABLE_PUBLIC_SHARING = True     # Allow public file sharing