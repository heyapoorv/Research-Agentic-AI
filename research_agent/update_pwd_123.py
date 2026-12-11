# pyrefly: ignore [missing-import]
from sqlalchemy import create_engine, text
from app.core.security import get_password_hash

engine = create_engine("postgresql://postgres:postgres@postgres:5432/research_agent")
with engine.begin() as conn:
    hash_val = get_password_hash("admin123")
    conn.execute(text("UPDATE users SET hashed_password = :hash WHERE email = 'admin@example.com'"), {"hash": hash_val})
print("Password updated successfully.")
