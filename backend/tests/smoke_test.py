import asyncio
import httpx
import json

async def smoke_test():
    url = "http://localhost:8000/api/v1/chat"
    tests = [
        "What is the fee fixed by the committee for UG Programmes?",
        "Are there any physical fitness facilities available for girls specifically?",
        "Who is the current President of the United States?" # Out of domain
    ]
    
    async with httpx.AsyncClient() as client:
        for q in tests:
            print(f"\\nQ: {q}")
            resp = await client.post(url, json={"question": q, "history": []}, timeout=60.0)
            if resp.status_code == 200:
                data = resp.json()
                print(f"A: {data['answer']}")
                print(f"Grounded: {data['grounded']}")
            else:
                print(f"Error: {resp.status_code} - {resp.text}")

if __name__ == "__main__":
    asyncio.run(smoke_test())
