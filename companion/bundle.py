"""Bundle the six explorers and core without a web server or CDN."""
from pathlib import Path
import re

WEB = Path(__file__).resolve().parents[1]/'online/mark-science-lab/web'

def bundle(phone=False):
    html=(WEB/'index.html').read_text(encoding='utf8')
    body=html[html.index('<section id="atlas"'):html.index('</section>')+10]
    css=(WEB/'atlas.css').read_text(encoding='utf8')
    js=''
    for name in ['universe','gestures','hands','atlas']:
        code=(WEB/(name+'.js')).read_text(encoding='utf8')
        js+=re.sub(r'^import .*?;\n|^export ', '',code,flags=re.M)+'\n'
    if not phone:
        js+="""
el('toLab').hidden=true;el('cam').hidden=true;
el('atlasHelp').innerHTML='<h2>Explore</h2>Tap a world twice to enter. Drag to rotate, scroll or pinch to zoom. Adjust the slider to test each model. Use the desktop package for camera gestures and the workbench. <button id="ok">Close</button>';
el('ok').onclick=()=>el('atlasHelp').close();
"""
    return '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JARVIS Universe</title><style>'+css+'</style></head><body><button id="atlasBack" hidden></button>'+body+'<script type="module">'+js+'</script></body></html>'

if __name__=="__main__":
    dest=Path(__file__).resolve().parent/"assets"/"universe.html"
    doc=bundle(True).replace("parent.postMessage('close-jarvis-lab','*')","location.href='jarvis:close'")
    dest.write_text(doc,encoding='utf8')
