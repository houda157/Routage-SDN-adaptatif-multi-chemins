import sys
mods = {}
for name in ("pulp", "mininet", "os_ken", "lightgbm", "networkx", "sklearn", "numpy"):
    try:
        m = __import__(name)
        mods[name] = getattr(m, "__version__", "?")
    except Exception as e:
        mods[name] = "MISSING: %r" % (e,)
print("python", sys.version.split()[0])
for k, v in mods.items():
    print(f"  {k}: {v}")
