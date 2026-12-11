import sys

with open('.env', 'r', encoding='utf-8', errors='ignore') as f:
    content = f.read()

content = content.replace('VITE_API_BASE_URL=http://localhost:8000', 'VITE_API_BASE_URL=/api/v1')
content = content.replace('VITE_SSE_BASE_URL=http://localhost:8000', 'VITE_SSE_BASE_URL=/api/v1')
content = content.replace('CORS_ALLOWED_ORIGINS=["http://localhost:5173", "http://localhost:3000"]', 'CORS_ALLOWED_ORIGINS=["http://localhost:5173", "http://localhost:3000", "http://localhost"]')

with open('.env', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed .env")
