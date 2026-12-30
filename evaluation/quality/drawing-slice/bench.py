"""Collect a new run, retaining partial output if the driver fails."""
import json, os, subprocess, sys
from pathlib import Path
from register import check, generate, digest

def main(out):
    check()
    out.mkdir()
    from jstring import Inspector
    import jstring
    package=Path(jstring.__file__).parent
    records={}
    for name,case in generate().items():
        source=case['source'].encode()
        records[name]=[]
        for hit in case['hits']:
            row={}
            for kind in ('slice','reaching'):
                try:
                    row[kind]=Inspector({'Canvas.java':source}).at(
                        'Canvas.java',*hit['cap'],facts=kind)['facts'][kind]
                except Exception as e:
                    row[kind]={'error':type(e).__name__}
            records[name].append(row)
    (out/'python.json').write_text(json.dumps(records,sort_keys=True)+'\n')
    versions={'engine':{p.name:digest(p) for p in sorted(package.glob('*.py'))},
              'python':sys.version.split()[0], 'rustc':subprocess.check_output(['rustc','-V'],text=True).strip(),
              'source':digest('src/main.rs'),'freeze':digest('freeze.json')}
    (out/'versions.json').write_text(json.dumps(versions,indent=2)+'\n')
    subprocess.run(['cargo','build','--offline','--locked','--release','-j1'],check=True)
    binary=Path(os.getenv('CARGO_TARGET_DIR','target'))/'release/drawing-slice'
    with (out/'rust.jsonl').open('xb') as f:
        subprocess.run([binary],stdout=f,check=True)
if __name__=='__main__':main(Path(sys.argv[1]))
