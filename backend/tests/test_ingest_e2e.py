import asyncio
import httpx
import sys

async def ingest_test():
    url = "http://localhost:8000/api/v1/admin/documents/upload"
    files = {'file': ('University Affiliation.pdf', open('app/documents/University Affiliation.pdf', 'rb'), 'application/pdf')}
    headers = {"X-Admin-Key": "skcet_admin_secret"}
    
    async with httpx.AsyncClient() as client:
        print("Uploading...")
        resp = await client.post(url, headers=headers, files=files, timeout=60.0)
        if resp.status_code == 200:
            print("Success:", resp.json())
        else:
            print(f"Error: {resp.status_code} - {resp.text}")

if __name__ == "__main__":
    asyncio.run(ingest_test())
