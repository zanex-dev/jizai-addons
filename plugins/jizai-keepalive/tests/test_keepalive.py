import tomllib
import unittest
from pathlib import Path
from unittest.mock import Mock
from jizai_keepalive import create_plugin, plan


class PolicyTests(unittest.TestCase):
    def test_entry(self):
        meta = tomllib.loads((Path(__file__).parents[1]/'pyproject.toml').read_text('utf-8'))
        self.assertEqual(meta['project']['entry-points']['jizaihou.plugins']['connection_keepalive'],
                         'jizai_keepalive:create_plugin')
        ctx = Mock()
        create_plugin().setup(ctx)
        ctx.register_command.assert_called_once_with('connection.keepalive.plan', plan)

    def test_delays(self):
        for q,b,m,a,d in [(29,False,0,'wait',1),(30,False,0,'probe',0),
                          (45,True,0,'wait',1),(0,False,1,'wait',5),
                          (5,False,1,'probe',0),(0,False,2,'stop',0),
                          (0,False,0,'wait',30)]:
            self.assertEqual(plan(quiet_s=q,busy=b,misses=m),
                             dict(action=a,after_s=d,timeout_s=5 if a=='probe' else 0))

    def test_invalid(self):
        for q,b,m in [(True,False,0),(-1,False,0),(0,1,0),(0,True,-1),(0,False,True),
                      (float('nan'),False,0),(float('inf'),True,0),(0,False,.5)]:
            with self.assertRaises(ValueError):
                plan(quiet_s=q,busy=b,misses=m)
