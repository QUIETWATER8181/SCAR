from common35 import *
import re,zipfile,subprocess,tempfile,os
def package():
    names={}
    for p in list(ROOT.iterdir())+list(OUT.iterdir()):
        if p.name=='SHA256.json' or not p.is_file():continue
        if p.parent==ROOT and p.suffix not in ('.py','.md','.html','.js','.in','.mjs'):continue
        if p.parent==OUT and p.suffix not in ('.json','.gz'):continue
        assert not p.is_symlink()
        names[p.relative_to(ROOT).as_posix()]=p
    for n,p in names.items():
        raw=p.read_bytes()
        if p.suffix=='.md':
            for ref in re.findall(r'\]\(([^)]+)\)',raw.decode()):
                assert ref in names or ref.startswith('https://arxiv.org/abs/'),ref
        if p.suffix=='.gz':raw=gzip.decompress(raw)
        assert (b'Authorization: '+b'Bearer') not in raw and (b'C:'+b'\\Users\\') not in raw,n
    f=ROOT/'SHA256.json'
    f.write_bytes(json.dumps({n:sha(p.read_bytes()) for n,p in names.items()},ensure_ascii=False,sort_keys=True,indent=2).encode())
    names[f.name]=f
    dest=ROOT/'SCAR35-43-认知运算离线研究包.zip'
    with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for n,p in sorted(names.items()):
            z.writestr(zipfile.ZipInfo(n,(2026,12,18,0,0,0)),p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    print(len(names),dest.stat().st_size,sha(dest.read_bytes()),flush=True)
    with tempfile.TemporaryDirectory(prefix='scar43-portable-') as d:
        with zipfile.ZipFile(dest) as z:
            assert z.testzip()==None
            z.extractall(d)
        cmd=[sys.executable,'-B','-S']
        child=dict(os.environ,PYTHONPATH='',PYTHONUTF8='1')
        for block in Path(d,'接口示例.md').read_text(encoding='utf8').split(chr(96)*3+'python\n')[1:]:
            subprocess.run(cmd+['-c',block.split(chr(96)*3)[0]],cwd=d,env=child,check=True)
        subprocess.run(cmd+['scar_ops.py'],cwd=d,env=child,check=True,capture_output=True)
        subprocess.run(cmd+['verify_all.py']+sys.argv[1:],cwd=d,env=child,check=True)
    print('isolated package passed')
if __name__=='__main__':package()

