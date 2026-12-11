import urllib.request
import urllib.error
import urllib.parse
import json
import time
import sys

base_url = "http://localhost:8000/api/v1"
headers = {"Content-Type": "application/json"}

# 1. Register / Login
print("Registering and logging in...")
req = urllib.request.Request(f"{base_url}/auth/register", data=json.dumps({
    "email": "acceptance_tester@example.com",
    "password": "password123",
    "full_name": "Acceptance Tester"
}).encode('utf-8'), headers=headers)
try:
    urllib.request.urlopen(req)
except urllib.error.HTTPError as e:
    print(f"Register error: {e.read().decode('utf-8')}")

req = urllib.request.Request(f"{base_url}/auth/login", data=urllib.parse.urlencode({
    "username": "acceptance_tester@example.com",
    "password": "password123"
}).encode('utf-8'))
try:
    with urllib.request.urlopen(req) as response:
        token_data = json.loads(response.read())
        token = token_data["access_token"]
except urllib.error.HTTPError as e:
    print(f"Login error: {e.read().decode('utf-8')}")
    sys.exit(1)
headers["Authorization"] = f"Bearer {token}"

# 2. Create Project
print("Creating project...")
req = urllib.request.Request(f"{base_url}/research", data=json.dumps({
    "title": "Acceptance Test Project",
    "description": "Full production pipeline test"
}).encode('utf-8'), headers=headers)
try:
    with urllib.request.urlopen(req) as response:
        project = json.loads(response.read())
        project_id = project["id"]
except urllib.error.HTTPError as e:
    print(f"Project creation error: {e.read().decode('utf-8')}")
    sys.exit(1)
print(f"Project ID: {project_id}")

import time
time.sleep(1)

# 3. Create Run
query = (
    "How have AI coding assistants affected software developer productivity and software quality? "
    "Compare evidence from randomized controlled trials, academic studies, industry/enterprise studies, "
    "developer surveys, and large-scale analyses. Identify where the evidence agrees and conflicts, "
    "distinguish productivity gains from code-quality and maintainability effects, explain methodological limitations, "
    "and identify important research gaps."
)

print("Starting run...")
req = urllib.request.Request(f"{base_url}/research/{project_id}/runs", data=json.dumps({
    "query": query,
    "depth_level": "comprehensive",
    "profile": "academic"
}).encode('utf-8'), headers=headers)
try:
    with urllib.request.urlopen(req) as response:
        run = json.loads(response.read())
        run_id = run["id"]
except urllib.error.HTTPError as e:
    print(f"Run creation error: {e.read().decode('utf-8')}")
    sys.exit(1)
print(f"Run ID: {run_id}")

# 4. Start Run execution
try:
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/start", data=b'', headers=headers)
    urllib.request.urlopen(req)
except urllib.error.HTTPError as e:
    print(f"Run start error: {e.read().decode('utf-8')}")
    sys.exit(1)

# 5. Monitor
print("Monitoring execution...")
start_time = time.time()
while True:
    try:
        req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/status", headers=headers)
        with urllib.request.urlopen(req) as response:
            status = json.loads(response.read())
            print(f"Status: {status['status']} | Elapsed: {int(time.time() - start_time)}s")
            if status['status'] in ['COMPLETED', 'FAILED', 'AWAITING_REVIEW', 'NEEDS_REVIEW']:
                break
    except Exception as e:
        print(f"Error polling: {e}")
    time.sleep(15)

print("\nFetching results...")
# Fetch tasks
req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/tasks", headers=headers)
with urllib.request.urlopen(req) as response:
    tasks = json.loads(response.read())
    with open("acceptance_tasks.json", "w") as f:
        json.dump(tasks, f, indent=2)

# Fetch sources
req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/sources", headers=headers)
with urllib.request.urlopen(req) as response:
    sources = json.loads(response.read())
    with open("acceptance_sources.json", "w") as f:
        json.dump(sources, f, indent=2)

# Fetch claims
req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/claims", headers=headers)
with urllib.request.urlopen(req) as response:
    claims = json.loads(response.read())
    with open("acceptance_claims.json", "w") as f:
        json.dump(claims, f, indent=2)
        
# Fetch report
try:
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/report", headers=headers)
    with urllib.request.urlopen(req) as response:
        report = json.loads(response.read())
        with open("acceptance_report.json", "w") as f:
            json.dump(report, f, indent=2)
except Exception as e:
    print(f"Report not found: {e}")

print(f"Finished. Research ID: {project_id}, Run ID: {run_id}")
