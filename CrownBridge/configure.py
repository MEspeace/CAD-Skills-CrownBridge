"""Generate the local unpacked extension. No remote calls.

configure.py             new extension folder with its own random key. Asks nothing.
configure.py --update    refresh the script files in place. Keeps key.js and the known IDs.
configure.py --old-flow  also store the IDs that only assembly_series.py needs. Works on a new or
                         an existing folder and keeps an existing key."""
from pathlib import Path
import json, re, secrets, sys

def valid(model,*documents):
    return re.fullmatch('[0-9]{1,24}',model) and all(re.fullmatch('[0-9a-f]{24}',v) for v in documents)

def write(base,dest,model='',project='',part=''):
    for f in (base/'extension-template').iterdir():
        if f.suffix not in ('.json','.js'):continue
        data=f.read_text(encoding='utf-8-sig')
        for k,v in [('MODEL',model),('PROJECT',project),('PART',part),('ASSEMBLY',part),('DRAWING',part)]:
            data=data.replace('__'+k+'__',v)
        (dest/f.name).write_text(data,encoding='utf8')
    if part:(dest/'target.json').write_text(json.dumps({'document':part,'model':model}),encoding='utf8')

def stored(dest):
    """The IDs of the old flow, or nothing when it was never set up."""
    f=dest/'target.json'
    if not f.is_file():return {}
    target=json.loads(f.read_text(encoding='utf8'))
    model=target.get('model')
    if model is None:
        # Before 0.6 the page ID was only stored in the generated manifest.
        found=set(re.findall(r'/solidworks/model\?id=([0-9]{1,24})"',(dest/'manifest.json').read_text(encoding='utf8')))
        if len(found)!=1:raise SystemExit('Cannot read the Bell test model ID from the old manifest')
        model=found.pop()
    if not valid(model,target['document']):raise SystemExit('Invalid document identifiers')
    return dict(model=model,part=target['document'])

def update(base):
    dest=base/'extension'
    if not (dest/'key.js').is_file():raise SystemExit('No configured extension to update')
    write(base,dest,**stored(dest))
    print('Updated. Reload the extension in chrome://extensions, then refresh the Bell pages:',dest)

def main(args=()):
    base=Path(__file__).resolve().parent
    if '--update' in args:return update(base)
    dest=base/'extension'
    ids={}
    if '--old-flow' in args:
        ids=dict(model=input('Bell test model ID: ').strip(),project=input('CrownCAD project ID: ').strip(),part=input('CrownCAD test part document ID: ').strip())
        if not valid(*ids.values()):raise SystemExit('Invalid document identifiers')
    known=(dest/'key.js').is_file()
    if known and not ids:raise SystemExit('The extension exists already. Use --update to refresh it: '+str(dest))
    if not known:dest.mkdir(exist_ok=False)
    write(base,dest,**ids)
    if not known:(dest/'key.js').write_text('const KEY="'+secrets.token_hex(32)+'"',encoding='utf8')
    print('Chrome unpacked extension:',dest)

if __name__=='__main__':main(sys.argv[1:])
