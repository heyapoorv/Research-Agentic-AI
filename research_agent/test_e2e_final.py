import urllib.request
import urllib.error
import urllib.parse
import json
import time

def run_e2e():
    base_url = "http://localhost:8000/api/v1"
    print("Registering and logging in...")
    
    # Register
    req = urllib.request.Request(f"{base_url}/auth/register", data=json.dumps({
        "email": "mcp_tester@example.com",
        "password": "password123",
        "full_name": "MCP Tester"
    }).encode('utf-8'), headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req)
    except urllib.error.HTTPError:
        pass # ignore if exists
        
    # Login
    req = urllib.request.Request(f"{base_url}/auth/login", data=urllib.parse.urlencode({
        "username": "mcp_tester@example.com",
        "password": "password123"
    }).encode('utf-8'))
    try:
        with urllib.request.urlopen(req) as response:
            token = json.loads(response.read())["access_token"]
    except urllib.error.HTTPError as e:
        print(f"Login failed: {e.read().decode('utf-8')}")
        return
        
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    print("Creating project...")
    req = urllib.request.Request(f"{base_url}/research", data=json.dumps({
        "title": "MCP E2E Verification",
        "description": "Verifying MCP production trace"
    }).encode('utf-8'), headers=headers)
    with urllib.request.urlopen(req) as response:
        project_id = json.loads(response.read())["id"]
    
    print("Creating run...")
    query = "Compare modern retrieval-augmented generation architectures, focusing on retrieval quality, reranking, citation grounding, and major limitations."
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs", data=json.dumps({
        "query": query
    }).encode('utf-8'), headers=headers)
    with urllib.request.urlopen(req) as response:
        run_id = json.loads(response.read())["id"]
    
    print(f"Starting run {run_id}...")
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/start", data=b'', headers=headers)
    urllib.request.urlopen(req)
    
    print("Polling status...")
    for i in range(120): # up to 6 minutes
        time.sleep(3)
        try:
            req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}", headers=headers)
            with urllib.request.urlopen(req) as response:
                status = json.loads(response.read()).get("status")
            print(f"Status: {status}")
            if status in ["completed", "failed", "cancelled", "awaiting_review"]:
                print(f"Finished with status: {status}")
                break
        except Exception as e:
            print(f"Error polling: {e}")
            
    print("Fetching tasks and sources...")
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/tasks", headers=headers)
    with urllib.request.urlopen(req) as response:
        tasks = json.loads(response.read())
        print(f"Tasks: {json.dumps(tasks, indent=2)}")
        
    req = urllib.request.Request(f"{base_url}/research/{project_id}/runs/{run_id}/sources", headers=headers)
    with urllib.request.urlopen(req) as response:
        sources = json.loads(response.read())
        print(f"Sources: {json.dumps(sources, indent=2)}")

    print(f"Research ID: {project_id}, Run ID: {run_id}")

if __name__ == "__main__":
    run_e2e()
