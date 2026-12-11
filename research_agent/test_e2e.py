import asyncio
import httpx

async def run_e2e():
    base_url = "http://localhost:8000/api/v1"
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Login (using form data)
        resp = await client.post(f"{base_url}/auth/login", data={
            "username": "test@example.com",
            "password": "password123"
        })
        resp.raise_for_status()
        token = resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        # 2. Create Project
        resp = await client.post(f"{base_url}/research", headers=headers, json={
            "title": "E2E Test Project",
            "description": "Integration testing"
        })
        resp.raise_for_status()
        project_id = resp.json()["id"]
        print(f"Created project: {project_id}")
        
        # 3. Create Run
        resp = await client.post(f"{base_url}/research/{project_id}/runs", headers=headers, json={
            "query": "What are the latest breakthroughs in agentic AI?"
        })
        resp.raise_for_status()
        run_id = resp.json()["id"]
        print(f"Created run: {run_id}")
        
        # 4. Start Run
        resp = await client.post(f"{base_url}/research/{project_id}/runs/{run_id}/start", headers=headers)
        resp.raise_for_status()
        print(f"Started run. Status: {resp.json()['status']}")
        
        # 5. Check Status loop
        import time
        for i in range(20):
            time.sleep(3)
            resp = await client.get(f"{base_url}/research/{project_id}/runs/{run_id}/status", headers=headers)
            status = resp.json()['status']
            print(f"Run status: {status}")
            if status in ["completed", "failed", "cancelled", "awaiting_review"]:
                break

if __name__ == "__main__":
    asyncio.run(run_e2e())
