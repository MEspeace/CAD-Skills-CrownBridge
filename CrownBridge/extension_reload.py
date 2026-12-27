"""Reload the unpacked CrownBridge extension after its files changed, then prove the loaded version.

Needs extension 0.6.0 or later and one open Bell design page. Refresh the Bell pages afterwards."""
import json
from pathlib import Path
from fastlink import Session

def main():
    want=json.loads((Path(__file__).resolve().parent/'extension'/'manifest.json').read_text(encoding='utf8'))['version']
    with Session() as s:old,new=s.reload_extension()
    print('扩展版本',old,'->',new)
    if new!=want:raise SystemExit('已加载版本与文件夹中的 '+want+' 不一致，请检查 Chrome 加载的是哪个文件夹')
    print('请刷新贝尔页面，旧页面中的脚本已失效')

if __name__=='__main__':main()
