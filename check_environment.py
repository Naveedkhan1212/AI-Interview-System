"""
Phase 1 environment checker.
Run:  python check_environment.py
Every line should say [OK] before you move to Phase 2.
"""
import importlib
import os
import sys

def ok(msg):   print(f"[OK]    {msg}")
def fail(msg): print(f"[FAIL]  {msg}")
def warn(msg): print(f"[WARN]  {msg}")

# 1. Python version
v = sys.version_info
(ok if (3, 10) <= (v.major, v.minor) <= (3, 12) else warn)(
    f"Python {v.major}.{v.minor}.{v.micro} (3.11 recommended; 3.10-3.12 supported)")

# 2. Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
    ok(".env loader ready" + ("" if os.path.exists(".env") else " (but .env file not found - copy .env.example)"))
except ImportError:
    fail("python-dotenv missing -> pip install -r requirements.txt")

# 3. Packages
packages = {
    "django": "Django", "MySQLdb": "mysqlclient", "fitz": "PyMuPDF",
    "numpy": "NumPy", "pandas": "Pandas", "sklearn": "scikit-learn",
    "spacy": "spaCy", "sentence_transformers": "Sentence Transformers",
    "requests": "requests",
}
for module, name in packages.items():
    try:
        importlib.import_module(module)
        ok(f"{name} installed")
    except Exception as e:
        fail(f"{name} not available ({e.__class__.__name__})")

# 4. spaCy English model
try:
    import spacy
    spacy.load("en_core_web_sm")
    ok("spaCy model en_core_web_sm loaded")
except Exception:
    fail("spaCy model missing -> python -m spacy download en_core_web_sm")

# 5. MySQL connection
try:
    import MySQLdb
    conn = MySQLdb.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"), passwd=os.getenv("DB_PASSWORD", ""))
    cur = conn.cursor()
    db = os.getenv("DB_NAME", "ai_interview_db")
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    ok(f"MySQL connected and database '{db}' exists")
    conn.close()
except Exception as e:
    fail(f"MySQL connection failed: {e}")

# 6. Ollama
try:
    import requests
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    models = [m["name"] for m in requests.get(f"{base}/api/tags", timeout=5).json().get("models", [])]
    wanted = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    ok(f"Ollama running. Models: {models or 'none'}")
    (ok if any(m.startswith(wanted) for m in models) else fail)(f"Model '{wanted}' pulled")
except Exception as e:
    fail(f"Ollama not reachable: {e}")
