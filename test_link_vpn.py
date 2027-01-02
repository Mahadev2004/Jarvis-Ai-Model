import unittest
from unittest.mock import patch
from types import SimpleNamespace
from vision import link_vpn as vpn


class SetupTests(unittest.TestCase):
    def test_status(self):
        data={"BackendState":"Running","TailscaleIPs":["fd7a:115c:a1e0::1","100.64.7.8"]}
        self.assertEqual(vpn.address(data),"100.64.7.8")
        for state in ("Stopped","NeedsLogin","Starting"):
            self.assertFalse(vpn.address(dict(data,BackendState=state)))
        self.assertFalse(vpn.address(dict(data,TailscaleIPs=["192.168.0.1"])))

    def test_qr(self):
        raw="https://192.168.1.10:8001/auto-login?key=TESTONLY"
        self.assertEqual(vpn.pair_url(raw,"100.100.9.8"),raw.replace("192.168.1.10","100.100.9.8"))
        for bad in ("8.8.8.8","100.128.0.1","100.63.255.255","foo"):
            with self.assertRaises(ValueError):vpn.pair_url(raw,bad)
        with self.assertRaises(ValueError):vpn.pair_url(raw.replace("https","http"),"100.90.0.1")

    @patch.dict("os.environ",{"ProgramFiles":"test","LOCALAPPDATA":"test"})
    @patch("vision.link_vpn.subprocess.run")
    @patch("vision.link_vpn.Path.is_file")
    def test_on_demand(self,present,run):
        present.return_value=False
        self.assertEqual(vpn.setup()[0],"missing")
        run.assert_not_called()
        self.assertEqual(vpn.setup(True)[0],"manual")
        present.side_effect=[False,True,True]
        run.side_effect=[SimpleNamespace(returncode=0),SimpleNamespace(returncode=0,stdout=b'{"BackendState":"Running","TailscaleIPs":["100.88.1.2"]}')]
        self.assertEqual(vpn.setup(True),("ready","100.88.1.2"))
        self.assertIn("Tailscale.Tailscale",run.call_args_list[0].args[0])
        self.assertEqual(run.call_args.args[0][-2:],["status","--json"])
