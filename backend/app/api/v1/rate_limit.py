from fastapi import Request, HTTPException, status
from collections import defaultdict
import time

# Simple in-memory rate limiter
RATE_LIMIT_DB = defaultdict(list)
MAX_REQUESTS_PER_MINUTE = 15

async def verify_rate_limit(request: Request):
    client_ip = request.client.host if request.client else "127.0.0.1"
    now = time.time()
    
    # Filter out old requests
    RATE_LIMIT_DB[client_ip] = [ts for ts in RATE_LIMIT_DB[client_ip] if now - ts < 60]
    
    if len(RATE_LIMIT_DB[client_ip]) >= MAX_REQUESTS_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment."
        )
        
    RATE_LIMIT_DB[client_ip].append(now)
    return True
