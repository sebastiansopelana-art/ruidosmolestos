import hashlib,importlib.util,pathlib,plistlib,stat,struct,tempfile,unittest,zipfile
spec=importlib.util.spec_from_file_location('mac_build',pathlib.Path(__file__).resolve().parents[1]/'desktop/assemble-mac.py')
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)

class MacPackageTests(unittest.TestCase):
    def test_roundtrip_preserves_relative_links_and_executable_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);source=root/'source';(source/'Demo.app/Contents/MacOS').mkdir(parents=True)
            executable=source/'Demo.app/Contents/MacOS/Demo';executable.write_bytes(b'fixture');executable.chmod(0o755)
            link=source/'Demo.app/Current';link.symlink_to('Contents')
            archive=root/'roundtrip.zip';M.pack(source,archive);restored=root/'restored';M.extract_runtime(archive,restored)
            self.assertTrue((restored/'Demo.app/Current').is_symlink())
            self.assertEqual((restored/'Demo.app/Current').readlink(),pathlib.Path('Contents'))
            self.assertEqual((restored/'Demo.app/Contents/MacOS/Demo').stat().st_mode&0o777,0o755)
            self.assertEqual((restored/'Demo.app/Current/MacOS/Demo').read_bytes(),b'fixture')

    def test_untrusted_paths_and_link_targets_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            for n,(name,data,mode) in enumerate([('../escape',b'x',stat.S_IFREG|0o644),('link',b'../escape',stat.S_IFLNK|0o777)]):
                archive=root/f'bad{n}.zip'
                with zipfile.ZipFile(archive,'w') as z:
                    item=zipfile.ZipInfo(name);item.external_attr=mode<<16;z.writestr(item,data)
                with self.assertRaises(ValueError):M.extract_runtime(archive,root/f'out{n}')

    def test_builder_verifies_hash_architecture_and_minimum_os_and_copies_only_console(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);archive=root/'runtime.zip';checksums=root/'SHA256SUMS'
            info={'CFBundleExecutable':'Electron','CFBundleShortVersionString':M.VERSION,'LSMinimumSystemVersion':'12.0'}
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('Electron.app/Contents/Info.plist',plistlib.dumps(info))
                item=zipfile.ZipInfo('Electron.app/Contents/MacOS/Electron');item.external_attr=(stat.S_IFREG|0o755)<<16
                z.writestr(item,b'\xcf\xfa\xed\xfe'+struct.pack('<I',0x01000007))
            checksums.write_text('0'*64+'  electron-v'+M.VERSION+'-darwin-x64.zip\n')
            with self.assertRaises(ValueError):M.build(archive,checksums,root/'bad')
            digest=hashlib.sha256(archive.read_bytes()).hexdigest();checksums.write_text(digest+'  electron-v'+M.VERSION+'-darwin-x64.zip\n')
            bundle,files=M.build(archive,checksums,root/'good')
            p=plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
            self.assertEqual(p['CFBundleExecutable'],'MegaHertz');self.assertEqual(p['LSMinimumSystemVersion'],'12.0')
            self.assertIn('aire/rmr-tecnology.html',files)
            self.assertNotIn('aire/studio-music.html',files)
            self.assertFalse((bundle/'Contents/Resources/app/web/aire/redaccion.html').exists())
            self.assertTrue((bundle/'Contents/Resources/app/integrity.json').exists())
            with self.assertRaises(ValueError):M.build(archive,checksums,root/'good')

if __name__=='__main__':unittest.main()
