"""Deterministic virtual time. One event is delivered to one named owner at a time."""
from collections import deque
from dataclasses import asdict, dataclass, field
from heapq import heappop, heappush



@dataclass(order=True, frozen=True)
class Event:
    due: int
    priority: int
    serial: int
    owner: str = field(compare=False)
    op: str = field(compare=False)
    args: tuple = field(compare=False)
    epoch: int = field(compare=False)


class Scheduler:
    def __init__(self):
        self.now = self.serial = self.epoch = 0
        self.queue = []
        self.stats = {}
        self.recent = deque(maxlen=240)
        self.sequence = 0

    def note(self, owner, op, detail="", source="model", **fields):
        self.sequence += 1
        self.recent.append(dict(seq=self.sequence, ms=self.now, epoch=self.epoch, owner=owner,
                                op=op, detail=str(detail)[:200], source=source, **fields))

    def reset(self):
        self.queue.clear()
        self.epoch += 1

    def post(self, ms, owner, op, *args, priority=10):
        if type(ms) is not int or not 0 <= ms <= 86400000 or len(self.queue) >= 8192:
            raise ValueError("Invalid delay or virtual queue full")
        self.serial += 1
        heappush(self.queue, Event(self.now+ms, priority, self.serial, owner, op, args, self.epoch))
        return self.serial

    def cancel(self, owner, op=None):
        from heapq import heapify
        self.queue[:] = [e for e in self.queue if not (e.owner == owner and (op is None or e.op == op))]
        heapify(self.queue)

    def advance(self, ms, deliver, elapse, budget=16384):
        if type(ms) is not int or not 0 <= ms <= 86400000:
            raise ValueError("Time must be 0..86400000 whole milliseconds")
        end = self.now+ms
        steps = 0
        while self.queue and self.queue[0].due <= end:
            if steps >= budget:
                raise RuntimeError("Virtual service loop exceeded event budget")
            event = heappop(self.queue)
            if event.epoch != self.epoch:
                continue
            then, self.now = self.now, event.due
            if then < self.now:
                elapse(self.now-then)
            if event.epoch == self.epoch:
                self.stats[event.owner] = self.stats.get(event.owner, 0)+1
                deliver(event)
                steps += 1
        then, self.now = self.now, end
        if then < end:
            elapse(end-then)
        return steps

    def pending(self, limit=12):
        return [asdict(e) for e in sorted(self.queue)[:limit]]


class VirtualCard:
    """File accounting at allocation-unit granularity. All bytes here are virtual."""
    def __init__(self, capacity=32*1024**3, inserted=True, unit=32768):
        self.capacity = capacity
        self.unit = unit
        self.inserted = inserted
        self.protected = False
        self.generation = 0
        self.files = {}
        self.reserved = {}

    def alloc(self, size):
        return ((size+self.unit-1)//self.unit)*self.unit

    @property
    def free(self):
        return max(0,self.capacity-sum(self.alloc(n) for n in self.files.values())
                   - sum(self.alloc(n) for n in self.reserved.values()))

    def configure(self, values):
        if not isinstance(values,dict) or not set(values) <= {"inserted","protected","capacity_mib"}:
            raise ValueError("Invalid simulated card property")
        for key in ("inserted","protected"):
            if key in values and type(values[key]) is not bool:
                raise ValueError("Card switches require a boolean")
        capacity=self.capacity
        if "capacity_mib" in values:
            cap=values["capacity_mib"]
            if type(cap) is not int or not 0<=cap<=1024*1024:
                raise ValueError("Invalid card capacity")
            capacity=cap*(1<<20)
            if capacity<self.capacity-self.free:
                raise ValueError("容量不能小于已写入和预留空间")
        if self.inserted != values.get("inserted",self.inserted):
            self.generation += 1
        self.inserted = values.get("inserted",self.inserted)
        self.protected = values.get("protected",self.protected)
        self.capacity = capacity

    def state(self):
        return dict(present=self.inserted, protected=self.protected, capacity=self.capacity, free=self.free,
                    reserved=sum(self.alloc(n) for n in self.reserved.values()), written=len(self.files),
                    allocation_unit=self.unit, generation=self.generation)


class Storage:
    """Two-slot transaction model. Plan and completion are per file, retirement is per exposure."""
    def __init__(self):
        self.cards = [VirtualCard(), VirtualCard(inserted=False)]
        self.active = {}

    def split(self, sizes, policy):
        if policy not in ("single", "sequential", "backup", "split"):
            raise ValueError("Unknown card policy")
        if not sizes or any(k not in ("J","R","V") or type(v) is not int or v<=0 for k,v in sizes.items()):
            raise ValueError("Invalid file plan")
        if policy=="backup":
            return [dict(sizes),dict(sizes)]
        if policy=="split":
            return [{k:v for k,v in sizes.items() if k!="J"},
                    {k:v for k,v in sizes.items() if k=="J"}]
        if policy=="sequential" and not self.can_fit(self.cards[0], sizes):
            return [{},dict(sizes)]
        return [dict(sizes), {}]

    @staticmethod
    def can_fit(card, plan):
        return (card.inserted and not card.protected and card.free>=sum(card.alloc(n) for n in plan.values())
                and len(card.files)+len(card.reserved)+len(plan)<=999999)

    def remaining(self, sizes, policy):
        def count(card, portion):
            if not card.inserted or card.protected:
                return 0
            amount = sum(card.alloc(n) for n in portion.values())
            return min(card.free//amount, max(0, 999999-len(card.files)-len(card.reserved))//len(portion))
        if policy == "sequential":
            return sum(count(c,sizes) for c in self.cards)
        return min(count(c,p) for c,p in zip(self.cards,self.split(sizes,policy)) if p)

    def begin(self, token, sizes, policy):
        if type(token) is not int or token <= 0 or token in self.active or any(t==token for card in self.cards for t,k in card.files):
            raise ValueError("Expected a new shutter token")
        plan=self.split(sizes,policy)
        for i,(c,p) in enumerate(zip(self.cards,plan),1):
            if p:
                if not c.inserted:
                    raise ValueError(f"卡槽 {i} 无卡")
                if c.protected:
                    raise ValueError(f"卡槽 {i} 已写保护")
                if not self.can_fit(c,p):
                    raise ValueError(f"卡槽 {i} 空间不足")
        items={}
        for i,(c,p) in enumerate(zip(self.cards,plan),1):
            for k,v in p.items():
                key=k+str(i)
                items[key]={"generation":c.generation,"length":v,"result":None}
                c.reserved[(token,key)] = v
        self.active[token]=items
        return list(items)

    def complete(self, token, key, success=True):
        items=self.active.get(token)
        if items is None or key not in items:
            return "stale"
        row=items[key]
        if row["result"] is not None:
            return "duplicate"
        c=self.cards[int(key[-1])-1]
        row["result"]=bool(success and c.inserted and not c.protected and row["generation"]==c.generation)
        return "ok" if row["result"] else "fail"

    def ready(self,token):
        """No commit while a file is outstanding or a different card is mounted."""
        items=self.active.get(token)
        if not items:
            return False
        for key,v in items.items():
            c=self.cards[int(key[-1])-1]
            if (v["result"] is not True or not c.inserted or c.protected
                    or c.generation!=v["generation"] or c.reserved.get((token,key))!=v["length"]):
                return False
        return True

    def end(self, token, commit=True):
        ok=commit and self.ready(token)
        items=self.active.pop(token,None)
        if items is None:
            return False
        for key,v in items.items():
            card=self.cards[int(key[-1])-1]
            card.reserved.pop((token,key),None)
        if ok:
            for key,v in items.items():
                self.cards[int(key[-1])-1].files[(token,key)]=v["length"]
        return bool(ok)

    def has(self, token, kind=None):
        return any(c.inserted and any(t==token and (kind is None or k[0]==kind) for t,k in c.files) for c in self.cards)

    def delete(self, token):
        owners=[(c,key) for c in self.cards for key in c.files if key[0]==token]
        if not owners or any(not c.inserted or c.protected for c,k in owners):
            raise ValueError("该组文件缺卡或受写保护")
        for c,key in owners:
            c.files.pop(key)
