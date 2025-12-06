import os
from pathlib import Path

from dotenv import load_dotenv

# Try to load from specific path if it exists, otherwise trust system envs
env_path = Path("/home/agruzdov/.envs/.env")
if env_path.exists():
    load_dotenv(env_path)
else:
    # Fallback: try loading .env from project root if present
    load_dotenv()

class Config:
    # Telegram
    API_ID_TG = int(os.getenv("API_ID_TG", "0"))
    API_HASH_TG = os.getenv("API_HASH_TG")
    
    # Parse TARGET_USER_ID into a list of integers
    _target_user_id_raw = os.getenv("TARGET_USER_ID", "")
    TARGET_USER_IDS = []
    if _target_user_id_raw:
        try:
            TARGET_USER_IDS = [int(uid.strip()) for uid in _target_user_id_raw.split(',') if uid.strip().isdigit()]
        except Exception:
             TARGET_USER_IDS = []
    
    # Keeping legacy TARGET_USER_ID for backward compatibility if needed (first one or None)
    TARGET_USER_ID = TARGET_USER_IDS[0] if TARGET_USER_IDS else None
    
    # ClickHouse
    CLICKHOUSE_HOST = os.getenv("CLICKHOUSE_HOST", "localhost")
    CLICKHOUSE_PORT = int(os.getenv("CLICKHOUSE_PORT", "8123"))
    CLICKHOUSE_USER = os.getenv("CLICKHOUSE_USER", "default")
    CLICKHOUSE_PASSWORD = os.getenv("CLICKHOUSE_PASSWORD", "")
    CLICKHOUSE_DB = os.getenv("CLICKHOUSE_DB", "chatbot") # Changed to 'chatbot'
    CLICKHOUSE_SECURE = os.getenv("CLICKHOUSE_SECURE", "False").lower() == "true"
    
    # Vertex AI
    VERTEX_PROJECT_ID = os.getenv("VERTEX_PROJECT_ID")
    VERTEX_LOCATION = os.getenv("VERTEX_LOCATION", "us-central1")
    
    # Vertex AI Credentials
    VERTEX_TYPE = os.getenv("VERTEX_TYPE")
    VERTEX_PRIVATE_KEY_ID = os.getenv("VERTEX_PRIVATE_KEY_ID")
    VERTEX_PRIVATE_KEY = os.getenv("VERTEX_PRIVATE_KEY", "").strip('"').strip("'").replace('\\n', '\n')
    VERTEX_CLIENT_EMAIL = os.getenv("VERTEX_CLIENT_EMAIL")
    VERTEX_CLIENT_ID = os.getenv("VERTEX_CLIENT_ID")
    VERTEX_AUTH_URI = os.getenv("VERTEX_AUTH_URI")
    VERTEX_TOKEN_URI = os.getenv("VERTEX_TOKEN_URI")
    VERTEX_AUTH_PROVIDER_X509_CERT_URL = os.getenv("VERTEX_AUTH_PROVIDER_X509_CERT_URL")
    VERTEX_CLIENT_X509_CERT_URL = os.getenv("VERTEX_CLIENT_X509_CERT_URL")
    VERTEX_UNIVERSE_DOMAIN = os.getenv("VERTEX_UNIVERSE_DOMAIN")
    
    # Model Config
    MODEL_ID = "gemini-2.5-flash" # Fast chat model
    ANALYSIS_MODEL_ID = "gemini-3-pro-preview" # Strong analysis model
    
    # Bot Behavior
    REPLY_DELAY_MIN = 10.0  # Min seconds to wait before typing
    REPLY_DELAY_MAX = 60.0  # Max seconds to wait before typing
    TYPING_SPEED_CHAR_SEC = 0.1 # Seconds per character for typing emulation
    MAX_TYPING_DURATION = 10.0 # Max seconds to show typing status
    
    # Proactive Messaging
    PROACTIVE_DELAY_MIN_MINUTES = int(os.getenv("PROACTIVE_DELAY_MIN_MINUTES", "10"))
    PROACTIVE_DELAY_MAX_MINUTES = int(os.getenv("PROACTIVE_DELAY_MAX_MINUTES", "60"))

config = Config()
