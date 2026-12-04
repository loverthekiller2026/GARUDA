from garuda.plugins import PLUGIN_CATALOG

def test_all_fourteen_registered_plugins_are_catalogued():
    assert len(PLUGIN_CATALOG) == 14
    assert len({plugin.key for plugin in PLUGIN_CATALOG}) == 14


def test_news_feeds_plugin_is_not_registered_or_advertised():
    from garuda.handlers.command_catalog import COMMAND_CATALOG

    assert all(plugin.key != "news_feeds" for plugin in PLUGIN_CATALOG)
    assert all(entry[0] != "news" for entry in COMMAND_CATALOG)
