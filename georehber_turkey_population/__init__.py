def classFactory(iface):
    from .plugin import TurkeyPopulationPlugin
    return TurkeyPopulationPlugin(iface)
