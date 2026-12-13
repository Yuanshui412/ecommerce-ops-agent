from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANNED = ["langchain", "langgraph", "llama-index", "chromadb", "mcp"]


def test_requirements_have_no_banned_stack():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for b in BANNED:
        assert b not in text
    for needed in ["fastapi", "uvicorn", "psycopg", "sqlglot", "pydantic", "pyyaml", "httpx", "openai"]:
        assert needed in text
