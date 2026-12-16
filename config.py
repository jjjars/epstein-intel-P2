import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent

def _load_dotenv():
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_dotenv()

def _path_env(key: str, default: Path) -> Path:
    val = os.environ.get(key, "").strip()
    return Path(val).expanduser() if val else default

DATA_DIR = _path_env("EPSTEIN_DATA_DIR", REPO_ROOT / "data")
DB_PATH = _path_env("EPSTEIN_DB_PATH", DATA_DIR / "master_evidence.db")
ARCHIVE_DIR = _path_env("EPSTEIN_ARCHIVE_DIR", REPO_ROOT / "archive")
EXTRACTED_IMGS_DIR = _path_env("EPSTEIN_EXTRACTED_IMGS_DIR", DATA_DIR / "extracted_images")
FACE_EMB_PATH = _path_env("EPSTEIN_FACE_EMB_PATH", DATA_DIR / "face_embeddings.npz")
REPORTS_DIR = _path_env("EPSTEIN_REPORTS_DIR", DATA_DIR / "reports")
BOARDS_DIR = _path_env("EPSTEIN_BOARDS_DIR", DATA_DIR / "boards")
BATCH1_DB = _path_env("EPSTEIN_BATCH1_DB", REPO_ROOT.parent / "epstein_portable" / "data" / "master_evidence.db")
VERIFY_LOG_PATH = _path_env("EPSTEIN_VERIFY_LOG", Path("/tmp/verify_batch2.log"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").strip()
