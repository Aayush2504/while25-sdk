import pytest

from while25 import ui


@pytest.fixture(autouse=True)
def clean():
    ui.reset()
    yield
    ui.reset()


def test_a_declared_panel_captures_its_tree():
    ui.panel("sensex_pulse", label="Sensex Pulse")
    ui.layout(
        ui.row(ui.metric("level"), ui.metric("chg")),
        ui.table("headlines"),
    )

    p = ui.take_declaration()
    assert p is not None
    assert p.panel_id == "sensex_pulse"
    assert p.label == "Sensex Pulse"
    assert p.root is not None
    assert [c.kind for c in p.root.children] == ["row", "table"]
    assert [c.slot for c in p.root.children[0].children] == ["level", "chg"]


def test_a_label_defaults_to_the_id_rather_than_being_blank():
    # A blank label renders as an unnamed tab the user cannot identify.
    ui.panel("pulse")
    assert ui.take_declaration().label == "pulse"


def test_a_leaf_label_defaults_to_its_slot():
    ui.panel("p")
    ui.layout(ui.metric("level"))
    p = ui.take_declaration()
    assert p.root.children[0].label == "level"


def test_layout_without_panel_is_refused():
    # Inventing an id would produce a panel the author never named and cannot
    # target from ctx.ui.push().
    with pytest.raises(ui.DeclarationError):
        ui.layout(ui.metric("level"))


def test_a_panel_needs_an_id():
    with pytest.raises(ui.DeclarationError):
        ui.panel("   ")


def test_a_leaf_needs_a_slot():
    with pytest.raises(ui.DeclarationError):
        ui.metric("")


def test_a_duplicate_slot_is_refused():
    # Both widgets would update on every push and the author could not tell
    # which one they meant.
    ui.panel("p")
    with pytest.raises(ui.DeclarationError):
        ui.layout(ui.row(ui.metric("level"), ui.text("level")))


def test_take_declaration_clears_so_two_files_cannot_see_each_other():
    ui.panel("p")
    ui.layout(ui.metric("a"))
    assert ui.take_declaration() is not None
    assert ui.take_declaration() is None


def test_declared_slots_walks_the_whole_tree():
    ui.panel("p")
    ui.layout(ui.row(ui.metric("a"), ui.row(ui.text("b"))), ui.table("c"))
    p = ui.take_declaration()
    assert ui.declared_slots(p) == {"a", "b", "c"}


def test_html_declares_a_slot_leaf_like_any_other_widget():
    # ui.html is the versatile HTML+CSS view — a normal slot-driven leaf, so
    # the whole existing pipeline (decl → engine → client) carries it opaquely.
    ui.panel("p")
    ui.layout(ui.html("view", label="Report"))
    p = ui.take_declaration()
    leaf = p.root.children[0]
    assert leaf.kind == "html"
    assert leaf.slot == "view"
    assert leaf.label == "Report"


def test_html_label_is_optional_unlike_the_other_widgets():
    # Every other leaf falls back to its slot name so an unnamed widget is
    # still identifiable. An html view usually writes its OWN heading, so a
    # forced caption would be platform chrome stacked on the author's title —
    # an empty label means "no caption", and the client honours that.
    ui.panel("p")
    ui.layout(ui.html("view"))
    assert ui.take_declaration().root.children[0].label == ""
    ui.reset()

    ui.panel("q")
    ui.layout(ui.metric("level"))
    assert ui.take_declaration().root.children[0].label == "level"


def test_html_needs_a_slot():
    with pytest.raises(ui.DeclarationError):
        ui.html("  ")


def test_view_is_the_block_tree_name_for_the_same_html_slot():
    # The AI skill tells authors to reach for ui.view FIRST; on the wire it is
    # the html widget kind — the pushed payload (a dict with `blocks`) decides
    # how the client renders it, so an older platform build shows the dict as text
    # rather than nothing.
    ui.reset()
    ui.panel("p", "P")
    ui.layout(ui.view("main"))
    leaf = ui.take_declaration().root.children[0]
    assert leaf.kind == "html"
    assert leaf.slot == "main"
    assert leaf.label == ""           # optional, like html: the tree has its own header


def test_view_needs_a_slot():
    with pytest.raises(ui.DeclarationError):
        ui.view("")


def test_view_and_html_cannot_share_a_slot():
    ui.panel("p")
    with pytest.raises(ui.DeclarationError):
        ui.layout(ui.view("x"), ui.html("x"))
