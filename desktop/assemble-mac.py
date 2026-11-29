"""Build a Mac Intel beta bundle on any host; preserve symlinks and executable modes."""
import argparse,hashlib,json,os,pathlib,plistlib,re,shutil,stat,struct,zipfile

ROOT=pathlib.Path(__file__).resolve().parent.parent
VERSION='43.8.13'
PRODUCT='MegaHertz.app'

def sha256(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def extract_runtime(archive,destination):
    """Extract regular entries first, then validated relative symlinks."""
    destination=destination.resolve();links=[]
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            path=destination/item.filename
            if not path.resolve().is_relative_to(destination):raise ValueError('Unsafe archive path')
            mode=item.external_attr>>16
            if stat.S_ISLNK(mode):
                target=z.read(item).decode()
                if os.path.isabs(target) or not (path.parent/target).resolve().is_relative_to(destination):raise ValueError('Unsafe archive symlink')
                links.append((path,target));continue
            if item.is_dir():path.mkdir(parents=True,exist_ok=True);continue
            path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(item) as src,path.open('wb') as dst:shutil.copyfileobj(src,dst)
            path.chmod(stat.S_IMODE(mode) or 0o644)
    for path,target in links:
        path.parent.mkdir(parents=True,exist_ok=True);path.symlink_to(target)

def copy_web(destination):
    queue=['aire/rmr-tecnology.html'];seen=set()
    while queue:
        name=queue.pop().split('?')[0].split('#')[0]
        if name in seen:continue
        seen.add(name);file=(ROOT/name).resolve()
        if not file.is_relative_to(ROOT) or not file.is_file():raise ValueError('Missing or unsafe asset: '+name)
        target=destination/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(file,target)
        if file.suffix not in ['.html','.css','.js','.svg']:continue
        text=file.read_text()
        refs=re.findall(r'(?:src|href)=["\']([^"\']+)["\']',text) if file.suffix=='.html' else []
        refs+=re.findall(r'url\(["\']?([^\)"\']+)',text)
        for ref in refs:
            if ref.startswith(('data:','http:','https:','#','blob:')):continue
            ref=ref.split('?')[0].split('#')[0]
            if ref:queue.append(ref.lstrip('/') if ref.startswith('/') else str(pathlib.PurePosixPath(name).parent/ref))
    return seen

def build(runtime,checksums,destination):
    digest=sha256(runtime)
    expected=next(line.split()[0] for line in checksums.read_text().splitlines() if line.endswith('electron-v'+VERSION+'-darwin-x64.zip'))
    if digest!=expected:raise ValueError('Official Electron SHA-256 mismatch')
    if destination.exists():raise ValueError('Build destination already exists; use a new directory')
    destination.mkdir(parents=True);extract_runtime(runtime,destination)
    bundle=destination/PRODUCT;(destination/'Electron.app').rename(bundle)
    contents=bundle/'Contents';plist=contents/'Info.plist';info=plistlib.loads(plist.read_bytes())
    if info.get('CFBundleShortVersionString')!=VERSION or info.get('LSMinimumSystemVersion')!='12.0':raise ValueError('Unexpected Electron version or system requirement')
    executable=contents/'MacOS'/info['CFBundleExecutable'];header=executable.read_bytes()[:8]
    if header[:4]!=b'\xcf\xfa\xed\xfe' or struct.unpack_from('<I',header,4)[0]!=0x01000007:raise ValueError('Runtime is not Mach-O Intel x86_64')
    executable.rename(contents/'MacOS'/'MegaHertz')
    info.update(CFBundleExecutable='MegaHertz',CFBundleIdentifier='ar.com.megahertz.beta5',CFBundleName='MegaHertz',CFBundleDisplayName='MegaHertz Beta 5',CFBundleShortVersionString='0.5.0',CFBundleVersion='5',LSMinimumSystemVersion='12.0',NSHumanReadableCopyright='MegaHertz · Sebastián Sopelana',NSHighResolutionCapable=True)
    plist.write_bytes(plistlib.dumps(info))
    # Electron's raw helper plists omit this field; signers must not infer it.
    for helper in contents.glob('Frameworks/*.app'):
        helper_plist=helper/'Contents/Info.plist';helper_info=plistlib.loads(helper_plist.read_bytes())
        binary=helper/'Contents/MacOS'/helper.stem
        if not binary.is_file():raise ValueError('Missing helper executable: '+helper.name)
        suffix=helper.stem.replace('Electron Helper','').strip(' ()').lower()
        helper_info.update(CFBundleExecutable=helper.stem,CFBundleIdentifier='ar.com.megahertz.beta5.helper'+('.'+suffix if suffix else ''),CFBundleVersion='5',CFBundleShortVersionString='0.5.0',LSMinimumSystemVersion='12.0')
        helper_plist.write_bytes(plistlib.dumps(helper_info))
    app=contents/'Resources'/'app';app.mkdir(parents=True)
    for name in ['main.cjs','package.json']:shutil.copy2(ROOT/'desktop'/name,app/name)
    files=copy_web(app/'web')
    hashes={str(f.relative_to(app)):sha256(f) for f in app.rglob('*') if f.is_file()}
    (app/'integrity.json').write_text(json.dumps({'version':'Beta 5 Mac Intel','electron':VERSION,'runtimeSHA256':digest,'files':hashes},indent=2))
    shutil.copy2(ROOT/'desktop'/'LEEME-Mac.txt',destination/'LEEME-Mac.txt')
    # Do not ship Electron's unrelated default app or command-line scaffolding.
    (contents/'Resources'/'default_app.asar').unlink(missing_ok=True)
    for item in destination.iterdir():
        if item.name not in [PRODUCT,'LEEME-Mac.txt']:
            if item.is_dir():shutil.rmtree(item)
            else:item.unlink()
    return bundle,files

def pack(destination,archive):
    """Finder-compatible ZIP with symbolic-link entries, not dereferenced copies."""
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for base,dirs,names in os.walk(destination,followlinks=False):
            for name in sorted(dirs+names):
                path=pathlib.Path(base)/name;relative=path.relative_to(destination).as_posix()
                if path.is_symlink():
                    info=zipfile.ZipInfo(relative);info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,os.readlink(path))
                elif path.is_file():z.write(path,relative)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('runtime',type=pathlib.Path);parser.add_argument('checksums',type=pathlib.Path);parser.add_argument('destination',type=pathlib.Path);args=parser.parse_args()
    bundle,files=build(args.runtime,args.checksums,args.destination.resolve());print(json.dumps({'bundle':str(bundle),'webFiles':len(files)}))
