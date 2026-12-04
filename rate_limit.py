from collections import defaultdict, deque
from time import time
from threading import Lock
from app.config import settings

class RateLimiter:
    def __init__(self): self.events=defaultdict(deque); self.lock=Lock()
    def check(self, session_id: str, ip: str):
        if settings.eval_mode: return True, 0
        now=time(); window=settings.rate_limit_window_sec
        keys=[("s:"+session_id,settings.rate_limit_per_session),("ip:"+ip,settings.rate_limit_per_ip)]
        with self.lock:
            for key,limit in keys:
                q=self.events[key]
                while q and now-q[0]>window: q.popleft()
                if len(q)>=limit: return False, max(1,int(window-(now-q[0])))
            for key,_ in keys: self.events[key].append(now)
        return True,0

rate_limiter=RateLimiter()
