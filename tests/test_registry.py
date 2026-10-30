"""
The feature registry: one declaration per tool.

Adding a tool used to need three edits -- the feature, a route in main.py, and
a card on the home page -- with nothing keeping the route and the card in
agreement. These pin the invariants that replace that coordination.
"""

import pytest

from features import registry
from features.registry import Feature


def test_every_declared_feature_is_consistent():
    """Validation runs at construction, so importing the registry proves this."""
    assert registry.FEATURES, "no features declared"


def test_built_features_are_exactly_those_with_routes():
    built = registry.built()
    assert built, "no tool is reachable"
    for f in built:
        assert f.route and f.route.startswith('/')
        assert callable(f.build)
        assert f.status == 'active'


def test_routes_are_unique():
    routes = [f.route for f in registry.built()]
    assert len(routes) == len(set(routes)), f"duplicate route in {routes}"


def test_titles_are_unique():
    titles = [f.title for f in registry.FEATURES]
    assert len(titles) == len(set(titles))


def test_unbuilt_features_offer_no_route():
    """A card for a tool that does not exist must not be clickable."""
    for f in registry.FEATURES:
        if not f.is_built:
            assert f.route is None
            assert f.status in ('coming_soon', 'planned')


def test_active_without_a_page_is_rejected():
    with pytest.raises(ValueError, match="no page to open"):
        Feature(title='Ghost', description='', icon='x', colour='primary',
                status='active')


def test_a_page_marked_not_ready_is_rejected():
    """Guards the inverse mistake: a finished tool left hidden by its status."""
    with pytest.raises(ValueError, match="should be 'active'"):
        Feature(title='Hidden', description='', icon='x', colour='primary',
                slug='hidden', build=lambda: None, status='planned')


def test_every_material_symbol_an_icon_names_is_in_the_font():
    """
    Quasar's `sym_o_` prefix draws from Material Symbols Outlined, which is
    a different font from the Material Icons everything else here uses, and
    the app asks for it by name rather than loading the whole family. An
    icon added without its glyph draws as its own name in words.
    """
    from ui import theme
    wanted = {f.icon[len('sym_o_'):] for f in registry.FEATURES
              if f.icon.startswith('sym_o_')}
    assert wanted, 'the two that use it'
    for name in wanted:
        assert name in theme.SYMBOL_NAMES, name
        assert name in theme.SYMBOLS, name


def test_the_symbols_font_is_subset_not_the_whole_family():
    from ui import theme
    assert 'icon_names=' in theme.SYMBOLS
    assert 'Material+Symbols+Outlined' in theme.SYMBOLS


# -- the overview's tour -----------------------------------------------------

def test_the_overview_tour_lights_what_the_page_draws(monkeypatch):
    """
    The overview draws its cards from this list, so its tour is tested here:
    every step said to be on the page from the start is drawn by it.
    """
    from features.home import page, tour
    from page_tree import drawn_page
    from tour_check import missing

    made = drawn_page(monkeypatch, page, page.create_home_page)
    assert missing(made, tour.STEPS) == []


def test_the_overview_tour_names_every_tool_that_can_be_opened():
    from features.home import tour
    named = ' '.join(point for step in tour.STEPS for point in step.points)
    for feature in registry.built():
        assert feature.title in named, feature.title
