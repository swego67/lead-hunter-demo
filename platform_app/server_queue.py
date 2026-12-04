"""One bounded FIFO search slot across independent pilot workspaces."""
from collections import deque
from contextlib import contextmanager
import threading
import uuid

class SearchQueue:
    def __init__(self):self.condition=threading.Condition();self.waiting=deque();self.active=None
    def for_user(self,uid):return UserSlot(self,uid)
    def status(self,uid):
        with self.condition:
            position=next((i+1 for i,(_,user) in enumerate(self.waiting) if user==uid),0)
            return {'active':bool(self.active and self.active[1]==uid),'position':position}

class UserSlot:
    def __init__(self,queue,uid):self.queue=queue;self.uid=uid
    @contextmanager
    def slot(self,stop):
        q=self.queue;item=(uuid.uuid4().hex,self.uid);owned=False
        with q.condition:
            q.waiting.append(item)
            while not stop.is_set():
                if q.active is None and q.waiting[0]==item:
                    q.waiting.popleft();q.active=item;owned=True;break
                q.condition.wait(.2)
            if not owned:q.waiting.remove(item)
        try:yield owned
        finally:
            with q.condition:
                if owned:q.active=None
                q.condition.notify_all()
