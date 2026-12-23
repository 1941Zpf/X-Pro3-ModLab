from unittest import TestCase
from emulator.xpro3_sim.timeline import Scheduler, Storage


class VirtualEvents(TestCase):
    def test_priority_reset_and_late(self):
        c=Scheduler()
        seen=[]
        def deliver(item):
            seen.append((item.op,c.now))
            if item.op=="reset":
                c.reset()
                c.post(1,"bus","fresh")
        c.post(10,"bus","old")
        c.post(10,"bus","reset",priority=1)
        c.post(0,"bus","first")
        c.advance(12,deliver,lambda ms:None)
        self.assertEqual(seen,[("first",0),("reset",10),("fresh",11)])
        self.assertEqual(c.now,12)

    def test_mirror_has_one_commit(self):
        s=Storage()
        s.cards[1].configure({"inserted":True,"capacity_mib":1})
        keys=s.begin(1,{"R":2048,"J":300},"backup")
        self.assertEqual(s.cards[1].free,1048576-65536)
        self.assertFalse(s.ready(1))
        for k in keys:
            self.assertEqual(s.complete(1,k),"ok")
        self.assertTrue(s.ready(1))
        self.assertEqual(s.complete(1,keys[0]),"duplicate")
        s.cards[1].configure({"inserted":False})
        s.cards[1].configure({"inserted":True})
        self.assertFalse(s.ready(1))
        self.assertFalse(s.end(1))
        self.assertEqual(s.complete(1,keys[0]),"stale")
        self.assertFalse(s.has(1))
        self.assertEqual(s.cards[1].free,1048576)

    def test_split_and_out_of_space(self):
        s=Storage()
        with self.assertRaises(ValueError):
            s.begin(1,{"J":1024,"R":1048576},"split")
        self.assertFalse(s.cards[0].reserved)
        s.cards[1].configure({"inserted":True,"capacity_mib":1})
        keys=s.begin(1,{"J":1024,"R":1048576},"split")
        self.assertCountEqual(keys,["J2","R1"])
        with self.assertRaises(ValueError):
            s.cards[1].configure({"capacity_mib":0})
        for k in keys:
            s.complete(1,k)
        self.assertTrue(s.end(1))
        s.cards[1].configure({"inserted":False})
        self.assertFalse(s.has(1,"J"))
        self.assertTrue(s.has(1,"R"))
        with self.assertRaises(ValueError):
            s.delete(1)
        s.cards[1].configure({"inserted":True})
        with self.assertRaises(ValueError):
            s.begin(1,{"J":10},"single")
        s.delete(1)
        self.assertFalse(s.has(1))
