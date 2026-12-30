"""Marks identify exact occurrences. Each read names its reaching definition."""
import hashlib,json,re
from pathlib import Path
def generate():
    cases={}
    def add(name,body,status='Solved'):
        # Mark definition @id or parameter %id. Read #id associates by author label.
        code='class Canvas { '+body+' }'
        source=''; defs={}; inputs={}; roots=[]; pos=0; current=None
        for m in re.finditer(r'(\w+)([@%#])(\d+)',code):
            source+=code[pos:m.end(1)]
            end=len(source.encode()); span=[end-len(m[1].encode()),end]
            tag,key=m[2],m[3]
            if tag!='#':
                assert key not in defs
                defs[key]=(span,tag=='%'); current=key; inputs[key]=[]
            elif source.endswith('drawWidth('+m[1]): roots.append((span,key))
            else: inputs[current].append((span,key))
            pos=m.end()
        source+=code[pos:]
        hits=[]
        for match in re.finditer(r'drawWidth\(([^()]*)\)',source):
            cap=[len(source[:p].encode()) for p in match.span(1)]
            row=dict(cap=cap,status=status)
            if status=='Solved':
                use,key=roots.pop(0);assert cap==use
                graph={}; todo=[key]
                while todo:
                    k=todo.pop()
                    if k in graph:continue
                    at,param=defs[k]
                    graph[k]=[at,param,[[u,defs[d][0]] for u,d in inputs[k]]]
                    todo.extend(d for _,d in inputs[k])
                row.update(last=defs[key][0],graph=sorted(graph.values()))
            hits.append(row)
        assert not roots
        cases[name]=dict(source=source,hits=hits)
    add('plain','void f(int n%0){drawWidth(n#0);}')
    add('kill','void f(int n%0,int b%1){int w@2=n#0; w@3=b#1; drawWidth(w#3);}')
    add('diamond','void f(int n%0){int x@1=n#0+2; int y@2=n#0-1; int w@3=x#1+y#2; drawWidth(w#3);}')
    add('copy','void f(int n%0){int x@1=n#0; int w@2=x#1; x@3=2; drawWidth(w#2); drawWidth(x#3);}')
    add('reuse','void f(int n%0){int w@1=n#0; drawWidth(w#1); w@2=w#1+w#1; drawWidth(w#2);}')
    add('unicode','void 画(int 宽%0){int 边@1=宽#0-1; drawWidth(边#1);} void g(int 宽%2){int 边@3=宽#2; drawWidth(边#3);}')
    add('empty','void f(int n){int x=n;}')
    for key,line in dict(unknown='drawWidth(w);',blank='int w; drawWidth(w);',branch='if(n>0)n=2; drawWidth(n);',loop='while(n>0)n--; drawWidth(n);',nested='int w=(n=1); drawWidth(w);',duplicate='int n=1; drawWidth(n);',inc='n++; drawWidth(n);',compound='n+=1; drawWidth(n);',later='drawWidth(n); n++;',expr='drawWidth(n+1);',invoke='int w=measure(); drawWidth(w);',multiple='int w=1,b=2; drawWidth(w);',broken='int w=; drawWidth(w);',block='{int w=n;} drawWidth(n);',wide='long w=1; drawWidth(w);',array='int w[]=null; drawWidth(w);',cast='int w=(int)n; drawWidth(w);').items():
        add(key,'void f(int n){'+line+'}','Unsupported')
    add('budget','void f(int n){'+'n=n+1;'*65+'drawWidth(n);}','Exhausted')
    add('length','void f(int n){'+' '*4100+'drawWidth(n);}','Exhausted')
    return cases
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check():
    assert json.loads(Path('cases.json').read_text())==generate()
    for p,h in json.loads(Path('freeze.json').read_text()).items():assert digest(p)==h,p
if __name__=='__main__':
    if not Path('freeze.json').exists():
        Path('cases.json').write_text(json.dumps(generate(),ensure_ascii=False,indent=2)+'\n')
        Path('freeze.json').write_text(json.dumps({p:digest(p) for p in ['register.py','cases.json','protocol.md','width.yml','Cargo.toml','Cargo.lock']},indent=2)+'\n')
    check()
