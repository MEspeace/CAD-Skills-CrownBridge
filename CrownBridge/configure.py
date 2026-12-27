"""Generate a local unpacked extension. No remote calls.

configure.py            new extension folder
configure.py --update   refresh the script files in place. Keeps key.js and the known IDs."""
from pathlib import Path
import json, re, secrets, sys

def write(base,dest,model,project,part):
    for f in (base/'extension-template').iterdir():
        if f.suffix not in ('.json','.js'):continue
        data=f.read_text(encoding='utf-8-sig')
        for k,v in [('MODEL',model),('PROJECT',project),('PART',part),('ASSEMBLY',part),('DRAWING',part)]:
            data=data.replace('__'+k+'__',v)
        (dest/f.name).write_text(data,encoding='utf8')
    (dest/'target.json').write_text(json.dumps({'document':part,'model':model}),encoding='utf8')

def update(base):
    dest=base/'extension'
    if not (dest/'key.js').is_file():raise SystemExit('No configured extension to update')
    target=json.loads((dest/'target.json').read_text(encoding='utf8'))
    model=target.get('model')
    if model is None:
        # Before 0.6 the page ID was only stored in the generated manifest.
        found=set(re.findall(r'/solidworks/model\?id=([0-9]{1,24})"',(dest/'manifest.json').read_text(encoding='utf8')))
        if len(found)!=1:raise SystemExit('Cannot read the Bell test model ID from the old manifest')
        model=found.pop()
    if not re.fullmatch('[0-9]{1,24}',model) or not re.fullmatch('[0-9a-f]{24}',target['document']):
        raise SystemExit('Invalid document identifiers')
    write(base,dest,model,'',target['document'])
    print('Updated. Reload the extension in chrome://extensions, then refresh the Bell pages:',dest)

def main():
    base=Path(__file__).resolve().parent
    if '--update' in sys.argv[1:]:return update(base)
    model=input('Bell test model ID: ').strip()
    project=input('CrownCAD project ID: ').strip()
    part=input('CrownCAD test part document ID: ').strip()
    if not re.fullmatch('[0-9]{1,24}',model) or not all(re.fullmatch('[0-9a-f]{24}',v) for v in (project,part)):
        raise SystemExit('Invalid document identifiers')
    dest=base/'extension'
    dest.mkdir(exist_ok=False)
    write(base,dest,model,project,part)
    (dest/'key.js').write_text('const KEY="'+secrets.token_hex(32)+'"',encoding='utf8')
    print('Chrome unpacked extension:',dest)

if __name__=='__main__':main()
