import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from weapon_collector.crash_diagnostics import Journal, match_native_dump


def dump(path, pid, when, code=0xc0000005):
    header = struct.pack('<4sIIIIIQ',b'MDMP',42899,2,32,0,when,0)
    directory = struct.pack('<6I',15,12,56,6,40,68)
    misc = struct.pack('<3I',12,1,pid)
    exc = struct.pack('<4I3Q',1,0,code,0,0,0,0)
    path.write_bytes(header+directory+misc+exc)
    os.utime(path,(when,when))


class CrashDiagnostics(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); self.place=self.root/'diagnostics'; self.clock=1800
        self.logs=self.root/'game'; self.logs.mkdir()

    def journal(self,pid=25):
        return Journal(self.place, crash_dirs=(self.logs,),pid=pid,clock=lambda:self.clock)

    def test_default_off_touches_no_files(self):
        j=self.journal()
        with j.operation('inspect.preview'):
            j.mark('movie.inspect')
        self.assertFalse(self.place.exists())

    def test_bound_and_no_user_text_in_report(self):
        j=self.journal(); j.configure(True,{'mod':'0.8.9','game':'BL2','sdk':'3.8.0','extra':'secret'})
        for _ in range(125):j.mark('movie.inspect')
        j.mark('/example/Hunter/IP/192.0.2.15'); j.environment('guest')
        with self.assertRaises(RuntimeError):
            with j.operation('inspect.preview'):
                raise RuntimeError('SteamID-SECRET C:\\Users\\Hunter private-inventory')
        r=j.report(); raw=json.dumps(r)
        self.assertEqual(r['classification'],'python_error'); self.assertEqual(r['environment']['mode'],'guest')
        self.assertLessEqual(len(r['events']),32); self.assertIn('RuntimeError',raw)
        for s in ('Hunter','192.0.2.15','SteamID','private-inventory','secret'):
            self.assertNotIn(s,raw)
        p=j.export(); self.assertEqual(p.suffix,'.txt'); self.assertNotIn('private-inventory',p.read_text('utf8'))
        j.delete(); self.assertFalse(p.exists()); self.assertIsNone(j.report())

    def test_clean_exit_and_idle_force_close_do_not_produce_report(self):
        a=self.journal(); a.configure(True,{'mod':'0.8.9','game':'BL2'}); a.mark('movie.inspect'); a.close()
        b=self.journal(26); b.configure(True,{'mod':'0.8.9','game':'BL2'}); self.assertIsNone(b.report())
        b.mark('movie.inspect')
        c=self.journal(27); c.configure(True,{'mod':'0.8.9','game':'BL2'}); self.assertIsNone(c.report())

    def test_abrupt_exit_is_not_a_crash_without_matching_dump(self):
        a=self.journal(); a.configure(True,{'mod':'0.8.9','game':'BL2'}); a.record('inspect.install','begin')
        self.clock=1810; dump(self.logs/'random.mdmp',55,1805)
        b=self.journal(26); b.configure(True,{'mod':'0.8.9','game':'BL2'})
        self.assertEqual(b.report()['classification'],'interrupted'); self.assertEqual(b.report()['events'][-1]['phase'],'begin')

    def test_dump_only_matching_pid_and_time_and_never_added_to_export(self):
        a=self.journal(); a.configure(True,{'mod':'0.8.9','game':'BL2'}); a.record('inspect.preview','begin')
        dump(self.logs/'private-file-name.mdmp',25,1808)
        self.clock=1810; b=self.journal(26); b.configure(True,{'mod':'0.8.9','game':'BL2'})
        r=b.report(); self.assertEqual(r['classification'],'native_crash'); self.assertEqual(r['exception_code'],'0xC0000005')
        self.assertNotIn('private-file-name',b.export().read_text('utf8'))
        self.assertIsNone(match_native_dump((self.logs,),25,1400,1490))

    def test_disk_failure_does_not_replace_original_exception(self):
        j=self.journal(); j.configure(True,{'mod':'0.8.9','game':'BL2'})
        with patch.object(j,'_save',side_effect=OSError('out of space')):
            with self.assertRaisesRegex(RuntimeError,'original'):
                with j.operation('inspect.preview'):raise RuntimeError('original')

    def test_record_rediscovers_and_sanitizes_existing_file(self):
        j=self.journal(); j.configure(True,{'mod':'0.8.9','game':'BL2'}); j.record('inspect.preview','begin')
        p=self.place/'session.json'; d=json.loads(p.read_bytes()); d['environment']['foo']='hidden'; d['events'][0]['extra']='leak'; p.write_text(json.dumps(d),'utf8')
        b=self.journal(26); b.configure(True,{'mod':'0.8.9','game':'BL2'}); text=b.export().read_text('utf8')
        self.assertNotIn('hidden',text); self.assertNotIn('leak',text)
