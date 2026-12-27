"""Generate a local, project-scoped unpacked extension. No remote calls."""
from pathlib import Path
import json, re, secrets

def main():
    model=input('Bell test model ID: ').strip()
    project=input('CrownCAD project ID: ').strip()
    part=input('CrownCAD test part document ID: ').strip()
    if not re.fullmatch('[0-9]{1,24}',model) or not all(re.fullmatch('[0-9a-f]{24}',v) for v in (project,part)):
        raise SystemExit('Invalid document identifiers')
    base=Path(__file__).resolve().parent
    dest=base/'extension'
    dest.mkdir(exist_ok=False)
    for f in (base/'extension-template').iterdir():
        if f.suffix not in ('.json','.js'):continue
        data=f.read_text(encoding='utf-8-sig')
        for k,v in [('MODEL',model),('PROJECT',project),('PART',part),('ASSEMBLY',part),('DRAWING',part)]:
            data=data.replace('__'+k+'__',v)
        if f.name=='manifest.json':
            manifest=json.loads(data)
            for script in manifest['content_scripts']:
                script['matches']=list(dict.fromkeys(script['matches']))
            data=json.dumps(manifest,ensure_ascii=False,indent=2)
        (dest/f.name).write_text(data,encoding='utf8')
    (dest/'target.json').write_text(json.dumps({'document':part}),encoding='utf8')
    (dest/'key.js').write_text('const KEY="'+secrets.token_hex(32)+'"',encoding='utf8')
    print('Chrome unpacked extension:',dest)

if __name__=='__main__':main()

