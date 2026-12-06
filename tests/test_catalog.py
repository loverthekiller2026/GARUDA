from garuda.plugins import PLUGIN_CATALOG

def test_all_sixteen_registered_plugins_are_catalogued():
    assert len(PLUGIN_CATALOG) == 16
    assert len({plugin.key for plugin in PLUGIN_CATALOG}) == 16


def test_news_feeds_plugin_is_not_registered_or_advertised():
    from garuda.handlers.command_catalog import COMMAND_CATALOG

    assert all(plugin.key != "news_feeds" for plugin in PLUGIN_CATALOG)
    assert all(entry[0] != "news" for entry in COMMAND_CATALOG)


def test_support_buttons_ignore_chat_ids_and_invalid_urls(monkeypatch):
    from garuda.handlers import command_catalog

    class DummySettings:
        support_group_url = "-1006051705747"
        support_channel_url = "not-a-url"

    monkeypatch.setattr(command_catalog, "Settings", DummySettings)
    assert command_catalog.build_support_buttons() == []


def test_support_buttons_keep_valid_telegram_links(monkeypatch):
    from garuda.handlers import command_catalog

    class DummySettings:
        support_group_url = "https://t.me/example_group"
        support_channel_url = "https://t.me/example_channel"

    monkeypatch.setattr(command_catalog, "Settings", DummySettings)
    buttons = command_catalog.build_support_buttons()
    assert [button.url for button in buttons] == [
        "https://t.me/example_group",
        "https://t.me/example_channel",
    ]
