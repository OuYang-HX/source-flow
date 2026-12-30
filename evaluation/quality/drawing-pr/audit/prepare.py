"""Assemble in a new directory. Run from audit/."""
from pathlib import Path
import sys
import shutil
root=Path('..')
out=Path(sys.argv[1])
out.mkdir()
(out/'src').mkdir()
for f in ['Cargo.toml','Cargo.lock','width.yml','cases.json']:
    shutil.copyfile(root/f,out/f)
s=(root/'src/main.rs').read_text()
s=s[:s.index('#[derive(Deserialize)]\nstruct Case')] + s[s.index('#[derive(Serialize)]\nstruct Hit'):s.index('fn update(')] + s[s.index('fn scan('):s.index('fn main(')]
(out/'src/main.rs').write_text(s+Path('tail.rs').read_text())
