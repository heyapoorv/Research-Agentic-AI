import requests
import time

BASE_URL = "http://localhost:8000/api/v1"

# 1. Login
login_data = {"username": "admin@example.com", "password": "adminpassword"}
r = requests.post(f"{BASE_URL}/auth/login", data=login_data)
r.raise_for_status()
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}
print("Logged in successfully.")

# 2. Create Project
project_data = {
    "title": "Solid State Batteries Test",
    "description": "Testing the background LangGraph worker"
}
r = requests.post(f"{BASE_URL}/research", json=project_data, headers=headers)
r.raise_for_status()
project_id = r.json()["id"]
print(f"Created project: {project_id}")

# 3. Create Run
run_data = {
    "query": "What is the current state and effectiveness of solid-state batteries in electric vehicles?"
}
r = requests.post(f"{BASE_URL}/research/{project_id}/runs", json=run_data, headers=headers)
r.raise_for_status()
run_id = r.json()["id"]
print(f"Created run: {run_id}")

# 4. Start Run
r = requests.post(f"{BASE_URL}/research/{project_id}/runs/{run_id}/start", headers=headers)
r.raise_for_status()
print(f"Started run: {run_id}")

# 5. Monitor Run Status
while True:
    r = requests.get(f"{BASE_URL}/research/{project_id}/runs/{run_id}/status", headers=headers)
    status = r.json()["status"]
    print(f"Current status: {status}")
    if status in ["completed", "failed", "cancelled", "awaiting_review"]:
        break
    time.sleep(3)

print("Test finished!")
