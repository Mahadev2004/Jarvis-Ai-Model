"""Launch only known hosted teaching tools. Never put transcripts in a URL."""
import re

SITES = ("cosmos", "genesis", "forge", "nexus")
MODULES = {
    "cosmos": {"orbits": ("astronomy", "solar system", "orbits"),
               "blackhole": ("black hole", "black holes"),
               "quantum": ("quantum", "qubit"), "waves": ("waves",)},
    "genesis": {"dna": ("dna", "d n a", "genetics"), "physics": ("experiment", "experiments", "physics", "pendulum"),
                "chemistry": ("chemistry", "molecules"), "anatomy": ("anatomy", "heart")},
    "forge": {"surface": ("mathematics", "maths", "math", "surface"),
              "beam": ("engineering", "cantilever"), "network": ("neural network", "neural net", "ai"),
              "board": ("whiteboard", "sketch board")},
    "nexus": {"library": ("research", "research notebook"), "papers": ("paper discovery", "research papers"),
              "graph": ("knowledge graph",), "imports": ("lab archive",)},
}
ROUTES = {name: (name, "") for name in SITES}
for site, modules in MODULES.items():
    for section, names in modules.items():
        ROUTES.update({name: (site, section) for name in names})


def destination(command):
    words = re.findall(r"[a-z0-9]+", command.lower())
    while words and words[0] in {"hey", "jarvis", "sakha", "jervis", "please"}:
        words.pop(0)
    match = re.fullmatch(r"(?:open|launch|show|start) (?:the )?(.+)|(.+) kholo", " ".join(words))
    if not match:
        return None
    name = (match[1] or match[2]).removesuffix(" lab")
    if name not in ROUTES:
        return None
    site, section = ROUTES[name]
    return site + ("#" + section if section else "")


def launch(target):
    import webbrowser
    site, _, section = target.partition("#")
    if site not in SITES or (section and section not in MODULES[site]):
        raise ValueError("Unknown workspace")
    url = f"https://jarvis-{site}.clymber-lab.workers.dev/"
    if section:
        url += "#" + section
    try:
        opened = webbrowser.open(url, new=2)
    except (OSError, webbrowser.Error):
        opened = False
    return f"Opening {site.title()}." if opened else f"Open this address in your browser: {url}"
