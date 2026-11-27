from garuda.plugins import PLUGIN_CATALOG

def test_all_thirteen_requested_plugins_are_catalogued():
    assert len(PLUGIN_CATALOG) == 13
    assert len({plugin.key for plugin in PLUGIN_CATALOG}) == 13
