"""On-demand Windows Tailscale setup. Never collect keys or change firewall rules."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit


def address(status):
    if status.get("BackendState")!="Running":
        return ""
    for raw in status.get("TailscaleIPs") or []:
        ip=ipaddress.ip_address(raw)
        if ip in ipaddress.ip_network("100.64.0.0/10"):
            return str(ip)
    return ""


def pair_url(url,ip):
    original=urlsplit(url)
    if original.scheme!="https" or original.port!=8001 or original.path!="/auto-login":
        raise ValueError("Unexpected pairing URL")
    if ipaddress.ip_address(ip) not in ipaddress.ip_network("100.64.0.0/10"):
        raise ValueError("Expected Tailscale IPv4")
    return original._replace(netloc=ip+":8001").geturl()


def setup(install=False):
    folder=Path(os.environ.get("ProgramW6432") or os.environ["ProgramFiles"])/"Tailscale"
    cli=folder/"tailscale.exe"
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
    if not cli.is_file():
        if not install:
            return "missing","Tailscale missing. Choose Install Tailscale to start Windows setup."
        winget=Path(os.environ["LOCALAPPDATA"])/"Microsoft/WindowsApps/winget.exe"
        if not winget.is_file():
            return "manual","Open the official installer, then retry."
        result=subprocess.run([str(winget),"install","--id","Tailscale.Tailscale","--exact","--source","winget",
                               "--disable-interactivity"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              creationflags=flags,timeout=240)
        if result.returncode or not cli.is_file():
            return "manual","Windows setup did not finish. Use the official installer, then retry."
    result=subprocess.run([str(cli),"status","--json"],capture_output=True,timeout=8,creationflags=flags)
    if result.returncode:
        return "login","Connect Tailscale from the Windows tray, then check again."
    ip=address(json.loads(result.stdout))
    if not ip:
        return "login","Sign in and connect Tailscale on both devices, then check again."
    return "ready",ip
