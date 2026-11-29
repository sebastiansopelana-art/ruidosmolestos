"""Offline integrity checks. This does not replace Apple's codesign/Gatekeeper policy."""
import hashlib,json,pathlib,plistlib,stat,struct,sys

def verify_code(path,info=None,resources=None):
    data=path.read_bytes()
    if data[:4]!=b'\xcf\xfa\xed\xfe':return None
    assert struct.unpack_from('<I',data,4)[0]==0x01000007,('Not Intel',path)
    n=struct.unpack_from('<I',data,16)[0];offset=32;signature=None
    for _ in range(n):
        cmd,size=struct.unpack_from('<II',data,offset)
        assert size>=8 and offset+size<=len(data)
        if cmd==0x1d:
            location,length=struct.unpack_from('<II',data,offset+8);signature=data[location:location+length]
        offset+=size
    assert signature and struct.unpack_from('>I',signature)[0]==0xfade0cc0,('Missing signature',path)
    count=struct.unpack_from('>I',signature,8)[0];blobs={}
    for i in range(count):
        kind,start=struct.unpack_from('>II',signature,12+i*8);length=struct.unpack_from('>I',signature,start+4)[0];blobs[kind]=signature[start:start+length]
    directories=[(k,v) for k,v in blobs.items() if k==0 or 0x1000<=k<=0x1005]
    assert directories
    primary=None
    for kind,cd in directories:
        magic,length,version,flags,hash_offset,ident,special,slots,limit=struct.unpack_from('>9I',cd)
        hash_size,hash_type,platform,page_power=struct.unpack_from('>4B',cd,36)
        assert magic==0xfade0c02 and length==len(cd) and flags&2
        algorithm={1:'sha1',2:'sha256',3:'sha256',4:'sha384'}[hash_type]
        if version>=0x20300 and not limit:limit=struct.unpack_from('>Q',cd,56)[0]
        page=1<<page_power
        assert slots==(limit+page-1)//page
        digest=lambda b:hashlib.new(algorithm,b).digest()[:hash_size]
        for i in range(slots):
            assert digest(data[i*page:min((i+1)*page,limit)])==cd[hash_offset+i*hash_size:hash_offset+(i+1)*hash_size],('Code page mismatch',path,i)
        for slot,file in [(1,info),(3,resources)]:
            if file and special>=slot:
                assert digest(file.read_bytes())==cd[hash_offset-slot*hash_size:hash_offset-(slot-1)*hash_size],('Sealed file mismatch',file)
        if kind==0:primary=hashlib.new(algorithm,cd).digest()[:20]
    return primary

def verify_bundle(bundle):
    contents=bundle/'Contents';info=plistlib.loads((contents/'Info.plist').read_bytes())
    assert info['LSMinimumSystemVersion']=='12.0' and info['CFBundleIdentifier']=='ar.com.megahertz.beta5'
    executable=contents/'MacOS'/info['CFBundleExecutable'];resources=contents/'_CodeSignature/CodeResources'
    assert executable.stat().st_mode&stat.S_IXUSR
    verify_code(executable,contents/'Info.plist',resources)
    binaries=0;links=0
    for p in bundle.rglob('*'):
        if p.is_symlink():
            assert p.exists() and p.resolve().is_relative_to(bundle.resolve()),('Broken or escaping symlink',p);links+=1
        elif p.is_file():
            with p.open('rb') as f:magic=f.read(4)
            if magic==b'\xcf\xfa\xed\xfe':verify_code(p);binaries+=1
    sealed=plistlib.loads(resources.read_bytes()).get('files2',{})
    for relative,entry in sealed.items():
        path=contents/relative
        if isinstance(entry,dict):
            if 'hash2' in entry:assert hashlib.sha256(path.read_bytes()).digest()==entry['hash2'],('Resource mismatch',path)
            if 'symlink' in entry:assert str(path.readlink())==entry['symlink']
            if 'cdhash' in entry and path.suffix=='.app':
                p=path/'Contents/Info.plist';meta=plistlib.loads(p.read_bytes());binary=path/'Contents/MacOS'/meta['CFBundleExecutable']
                assert verify_code(binary,p,path/'Contents/_CodeSignature/CodeResources')==entry['cdhash'],('Nested signature mismatch',path)
    app=contents/'Resources/app';manifest=json.loads((app/'integrity.json').read_text())
    for name,digest in manifest['files'].items():assert hashlib.sha256((app/name).read_bytes()).hexdigest()==digest,name
    return {'signedMachOBinaries':binaries,'validSymlinks':links,'applicationFiles':len(manifest['files']),'sealedResources':len(sealed)}

if __name__=='__main__':print(json.dumps(verify_bundle(pathlib.Path(sys.argv[1])),indent=2))
