import fcntl
from pathlib import Path
import tempfile
import unittest
from analysis_runner import execute

class RunnerContract(unittest.TestCase):
    def test_cache_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            first=execute('packed_correction',d)
            self.assertEqual(first['status'],'complete'); self.assertFalse(first['cached'])
            self.assertTrue(execute('packed_correction',d)['cached'])
            (Path(first['receipt']).parent/'stdout.json').write_text('{}')
            with self.assertRaises(RuntimeError): execute('packed_correction',d)
    def test_live_lock_and_validation(self):
        with tempfile.TemporaryDirectory() as d:
            with (Path(d)/'runner.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaisesRegex(RuntimeError,'currently running'): execute('review_packed',d)
        with self.assertRaises(ValueError): execute('arbitrary_shell')
        with self.assertRaises(ValueError): execute('review_packed',timeout=31)

if __name__=='__main__': unittest.main()
