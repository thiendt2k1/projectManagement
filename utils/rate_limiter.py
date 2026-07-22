import time
from collections import defaultdict
from flask import request, jsonify

# Key: (ip_address, endpoint), Value: list of request timestamps
_rate_limits = defaultdict(list)

def rate_limit(limit=5, period=600):
    """
    In-memory rate limiter decorator.
    Default: 5 requests per 10 minutes (600 seconds)
    Only applies to POST requests so GET page loads are not blocked.
    """
    def decorator(f):
        from functools import wraps
        @wraps(f)
        def wrapped(*args, **kwargs):
            if request.method == 'POST':
                ip = request.remote_addr
                endpoint = request.path
                now = time.time()
                
                # Clean up old timestamps outside the time window
                _rate_limits[(ip, endpoint)] = [t for t in _rate_limits[(ip, endpoint)] if now - t < period]
                
                if len(_rate_limits[(ip, endpoint)]) >= limit:
                    return jsonify({"error": "Too many requests. Rate limit exceeded. Please try again later."}), 429
                    
                _rate_limits[(ip, endpoint)].append(now)
            return f(*args, **kwargs)
        return wrapped
    return decorator
