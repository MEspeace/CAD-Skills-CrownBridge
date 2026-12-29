"""Run the extension template tests with Node.js, when it is installed."""
import json,re,shutil,subprocess,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent
NODE=shutil.which('node')

class Extension(unittest.TestCase):
    @unittest.skipUnless(NODE,'Node.js is optional')
    def test_scripts(self):
        p=subprocess.run([NODE,'--test',str(HERE/'test_extension.cjs')],capture_output=True,encoding='utf8',timeout=120)
        self.assertEqual(p.returncode,0,p.stdout[-6000:]+p.stderr[-2000:])
        self.assertRegex(p.stdout,r'pass [1-9]')
    def test_manifest_scope(self):
        m=json.loads((HERE/'extension-template/manifest.json').read_text(encoding='utf8'))
        self.assertNotIn('permissions',m)
        self.assertEqual(m['host_permissions'],['http://127.0.0.1/*','https://v2.bell-lab.com/*'])
        urls={u for s in m['content_scripts'] for u in s['matches']}
        self.assertEqual(urls,{'https://cad-aps2.crowncad.com/cad/workspace/p/*','https://v2.bell-lab.com/solidworks/*','https://v2.bell-lab.com/assembly/*','https://v2.bell-lab.com/drawing/*'})
        # Every script that runs in the CAD frame checks that Bell embeds it.
        for f in ('client.js','frames-main.js','capabilities-main.js'):
            self.assertRegex((HERE/'extension-template'/f).read_text(encoding='utf8'),r"ancestorOrigins\[0\]\s*!==\s*'https://v2\.bell-lab\.com'")

if __name__=='__main__':unittest.main()
