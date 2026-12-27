import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class WorkflowTests(unittest.TestCase):
    def test_page_warns_when_collection_stops(self):
        page = Path('site/index.html').read_text()
        self.assertIn('id="velho"', page)
        self.assertIn("$('velho')", page)

    def test_tests_run_before_collecting(self):
        workflow = Path('.github/workflows/update.yml').read_text()
        self.assertIn('python3 -m unittest discover', workflow)
        self.assertLess(workflow.index('unittest discover'), workflow.index('python3 collect.py'))

    def test_push_failure_stops_persistence_step(self):
        workflow = Path('.github/workflows/update.yml').read_text()
        part = workflow.split('      - name: Gravar dados (só se mudaram)', 1)[1]
        block = part.split('        run: |\n', 1)[1].split('      - uses:', 1)[0]
        script = '\n'.join(line[10:] for line in block.splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            fake_git = Path(tmp) / 'git'
            fake_git.write_text('#!/bin/sh\nif [ "$1" = push ]; then exit 1; fi\nexit 0\n')
            fake_git.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ['PATH'])
            result = subprocess.run(['bash', '-e', '-c', script], env=env, capture_output=True)
        self.assertNotEqual(result.returncode, 0, 'falha de push foi ignorada')


if __name__ == '__main__':
    unittest.main()
