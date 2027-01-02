import os
from pathlib import Path
import sys
from unittest import TestCase,skipUnless
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
import subprocess
from vision import signin


class Startup(TestCase):
    def test_preferences(self):
        stage=Mock()
        for saved,location,present,want in [(True,'',False,True),(False,'',False,False),
             (True,str(signin.ENTRY),True,False),(True,'old',False,False),(True,'old',True,True)]:
            stage.settings.value.side_effect=[saved,location]
            with patch.dict(os.environ,{'JARVIS_UNATTENDED':'','GITHUB_ACTIONS':''}),patch.object(signin.os,'name','nt'),patch.object(signin,'enabled',return_value=present),patch.object(signin,'set_enabled') as enable:
                signin.register(stage)
                self.assertEqual(enable.called,want)
    def test_unattended(self):
        with patch.dict(os.environ,{'JARVIS_UNATTENDED':'1'}),patch.object(signin,'set_enabled') as enable:
            signin.register(Mock())
            enable.assert_not_called()

    @skipUnless(os.name=='nt','Windows shell shortcut integration')
    def test_startup_shortcut(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"Test account & profile"
            root.mkdir()
            (root/'main.py').touch()
            entry=root/'run.py'
            entry.touch()
            pythonw=Path(sys.executable).with_name('pythonw.exe')
            folder=root/'Startup'
            for _ in range(2):signin.configure(folder,True,pythonw,entry,root)
            link=folder/signin.LABEL
            self.assertEqual(list(folder.iterdir()),[link])
            cmd="""$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:JV_LINK)
if (($s.TargetPath -ne $env:JV_PYTHON) -or ($s.WorkingDirectory -ne $env:JV_LIVE) -or ($s.Arguments -ne $env:JV_ARGUMENTS)) {exit 1}"""
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],check=True,
                env=dict(os.environ,JV_LINK=str(link),JV_PYTHON=str(pythonw),JV_LIVE=str(root),
                         JV_ARGUMENTS=f'-E -X utf8 "{entry}" --widget'))
            signin.configure(folder,False,pythonw,entry,root)
            self.assertFalse(link.exists())


class LegacyPin(TestCase):
    @patch.dict(os.environ, {"SystemRoot": "C:/Windows"})
    def test_jarvis_only(self):
        from vision.windows_icon import owns_pin
        root = "C:/Sahil/Jarvis-Ai-Model-main"
        cmd = "C:/Windows/System32/cmd.exe"
        self.assertTrue(owns_pin(cmd, '/d /c "'+root+'/Start-JARVIS.cmd"', "",root))
        self.assertTrue(owns_pin(cmd,"/d /c Start-JARVIS.cmd",root,root))
        self.assertFalse(owns_pin(cmd,"/d /c Start-JARVIS.cmd","C:/Other",root))
        self.assertFalse(owns_pin(cmd,"/d /c Start-JARVIS.cmd & echo test",root,root))
        self.assertFalse(owns_pin(cmd,"",root,root))
        self.assertFalse(owns_pin("C:/Other/cmd.exe","/d /c Start-JARVIS.cmd",root,root))
        self.assertFalse(owns_pin(cmd,'/c "C:/Other/Start-JARVIS.cmd"',root,root))
