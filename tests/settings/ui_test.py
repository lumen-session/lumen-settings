"""Builds every page of Lumen Settings and changes settings through its widgets."""
import json, os, shutil, subprocess, sys, time, unittest, unittest.mock
import cairo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

PREFIX = sys.argv[1]
sys.path.insert(0, PREFIX + "/share/lumen-wm")
import lumen_config, lumen_system, lumen_ui
import lumen_pages_gallery
import lumen_pages, lumen_pages_screens as screens

CONF = os.environ["XDG_CONFIG_HOME"]
RC = CONF + "/lumen/rc.xml"
WALLS = os.environ["XDG_DATA_HOME"] + "/lumen-wm/wallpapers"

def spin(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end or time.time() < end + 10 and screens.CHANGE["on"]:       # what was begun ends
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.01)

def calls():
    try:
        with open(os.environ["CALLS"]) as f:
            return f.read()
    except OSError:
        return ""

errors = []
sys.excepthook = lambda *a: errors.append(a[1])
app = lumen_ui.App(lumen_config.Config(RC), lumen_pages.PAGES)
app.window.show_all()
spin()

class Case(unittest.TestCase):
    def setUp(self):
        del errors[:]

    def tearDown(self):
        self.assertEqual(errors, [])

    def open(self, page):
        app.show(page)
        spin(0.3)
        self.assertEqual(errors, [])
        return app.widgets

    def build(self, page):
        app.build(page)
        spin(0.6)
        self.assertEqual(errors, [])
        return app.widgets

    def value(self, path):
        spin()
        return lumen_config.Config(RC).get(path)

    def test_every_page_builds(self):
        self.assertGreaterEqual(len(lumen_pages.PAGES), 16)
        for page in lumen_pages.PAGES:
            with self.subTest(page=page.id):
                self.open(page.id)
                self.assertEqual(errors, [], page.id)
                self.assertEqual(app.failed, {}, page.id)
                if os.environ.get("SHOTS"):
                    subprocess.run(["import", "-window", "root", "%s/%s.png" % (os.environ["SHOTS"], page.id)])

    def test_search_finds_a_page(self):
        app.search.set_text("separ")
        spin(0.2)
        self.assertEqual(app.visible_pages(), ["windows"])
        app.search.set_text("")

    def test_gap_and_snap(self):
        w = self.open("windows")
        w["snap/gap"].set_value(14)
        self.assertEqual(self.value("snap/gap"), "14")
        w["snap/enabled"].set_active(False)
        self.assertEqual(self.value("snap/enabled"), "no")

    def test_easier_windows(self):
        w = self.open("windows")
        self.assertEqual(w["resize/margin"].get_value(), 8)
        self.assertTrue(w["snap/edges"].get_active())
        w["resize/margin"].set_value(16)
        self.assertEqual(self.value("resize/margin"), "16")
        w["snap/edges"].set_active(False)
        self.assertEqual(self.value("snap/edges"), "no")
        w = self.open("appearance")
        self.assertEqual(w["theme/buttonSize"].get_active_id(), "0")
        self.assertEqual(w["theme/buttonSize"].get_active_text(), "Pequeño")
        w["theme/buttonSize"].set_active_id("24")
        self.assertEqual(self.value("theme/buttonSize"), "24")
        w["theme/buttonSize"].set_active_id("0")
        self.assertEqual(self.value("theme/buttonSize"), "0")

    def test_window_manager_takes_the_desktops(self):
        w = self.open("desktops")
        w["desktops/number"].set_value(3)
        spin(1.5)
        out = subprocess.run(["xprop", "-root", "_NET_NUMBER_OF_DESKTOPS"], capture_output=True, text=True).stdout
        self.assertEqual(out.split()[-1], "3")
        w = app.widgets              # the page was made anew
        w["names:0"].set_text("web")
        w["names:0"].emit("activate")
        spin(1.5)
        out = subprocess.run(["xprop", "-root", "_NET_DESKTOP_NAMES"], capture_output=True, text=True).stdout
        self.assertIn('"web"', out)

    def test_window_theme(self):
        w = self.open("appearance")
        w["theme:Lumen-Nord"].clicked()
        self.assertEqual(self.value("theme/name"), "Lumen-Nord")

    def test_appearance_has_a_tab_for_each_group(self):
        app.tabs.clear()
        tabs = self.build("appearance")["tabs"]
        titles = [tabs.child_get_property(c, "title") for c in tabs.get_children()]
        self.assertEqual(titles, ["Tema", "Ventanas y menús", "Transparencia", "Efectos", "Texto e iconos"])
        self.assertEqual(tabs.get_visible_child_name(), "theme")
        self.assertTrue(app.widgets["preview"].get_mapped())
        for child in tabs.get_children():
            tabs.set_visible_child(child)
            spin(0.2)
            self.assertEqual([c for c in tabs.get_children() if c.get_mapped()], [child])
            self.assertTrue(app.widgets["preview"].get_mapped(), "over every tab")
            if os.environ.get("SHOTS"):
                subprocess.run(["import", "-window", "root", "%s/appearance-%s.png" % (
                    os.environ["SHOTS"], tabs.get_visible_child_name())])
        self.assertLessEqual(app.window.get_allocated_width(), 1000, "the tabs fit in the window")
        tabs.set_visible_child_name("effects")
        self.assertEqual(self.build("appearance")["tabs"].get_visible_child_name(), "effects", "made anew")
        self.build("windows")
        self.assertEqual(self.build("appearance")["tabs"].get_visible_child_name(), "effects", "back from another")

    def compositor(self, text=None):
        """A picom.conf for this case: Lumen's own, or text."""
        conf = CONF + "/picom/picom.conf"
        os.makedirs(CONF + "/picom", exist_ok=True)
        if text is None:
            with open(os.environ["LUMEN_PREFIX"] + "/share/lumen-wm/setup/picom.conf") as f:
                text = f.read()
        with open(conf, "w") as f:
            f.write(text)
        self.addCleanup(lambda: os.path.exists(conf) and os.remove(conf))
        self.addCleanup(app.files.clear)
        return lumen_system.Picom(conf)

    def test_what_is_seldom_changed_is_folded_away(self):
        self.compositor()
        app.unfolded.clear()
        w = self.build("appearance")
        self.assertNotIn("more:theme", w)
        for name in ("frames", "transparency", "effects", "fonts"):
            w["tabs"].set_visible_child_name(name)
            spin(0.4)
            self.assertFalse(w["more:" + name].get_expanded())
            for state in ("", "-more"):
                w["more:" + name].set_expanded(bool(state))
                spin(0.4)
                if os.environ.get("SHOTS"):
                    subprocess.run(["import", "-window", "root", "%s/look-%s%s.png" % (os.environ["SHOTS"], name, state)])
        self.assertTrue(self.build("appearance")["more:fonts"].get_expanded(), "made anew")
        self.assertLessEqual(app.window.get_allocated_width(), 1000)
        app.unfolded.clear()

    def test_details_are_seen_only_while_they_matter(self):
        self.compositor()
        app.unfolded.add(("appearance", "transparency"))
        w = self.build("appearance")
        w["tabs"].set_visible_child_name("transparency")
        for switch, detail in (("shelf/textShadow", "shelf/textShadowBlur"),
                               ("picom:blur-ripple", "picom:blur-ripple-speed")):
            for on in (True, False):
                w[switch].set_active(on)
                spin(0.6)
                self.assertEqual(w[detail].get_mapped(), on, detail)
        app.unfolded.clear()

    def test_title_bar_buttons_by_name(self):
        w = self.build("appearance")
        names, entry = w["titlebar-buttons"], w["theme/titleLayout"]
        names.set_active_id("CIMNL")
        self.assertEqual(self.value("theme/titleLayout"), "CIMNL")
        self.assertEqual(entry.get_text(), "CIMNL")
        for order, name in (("NLC", "Solo cerrar"), ("LC", "Personalizado"), ("SLC", "Personalizado"),
                            ("NLIMC", "Los tres, a la derecha")):
            entry.set_text(order)
            entry.emit("activate")
            self.assertEqual(self.value("theme/titleLayout"), order)
            self.assertEqual(names.get_active_text(), name)
        self.assertEqual(len(names.get_model()), 5, "one custom order at most")

    def test_search_finds_what_is_in_the_tabs(self):
        self.addCleanup(app.search.set_text, "")
        self.addCleanup(app.unfolded.clear)
        for words, tab in (("fuente", "fonts"), ("menus", "frames"), ("contorno", "transparency"),
                           ("minimizar", "effects")):
            self.open("windows")
            app.search.set_text(words)
            spin(0.2)
            self.assertIn("appearance", app.visible_pages(), words)
            for row in app.list.get_children():
                if row.family.pages[0].id == "appearance":
                    app.list.select_row(row)
            self.assertEqual(app.widgets["tabs"].get_visible_child_name(), tab, words)
        self.open("windows")
        app.search.set_text("contorno")
        app.search.emit("activate")
        spin(0.4)
        self.assertTrue(app.widgets["more:transparency"].get_expanded(), "it is among the rest")

    def test_a_compositor_file_with_decimals_or_nonsense(self):
        for text, corners in (("corner-radius = 9.0;\nshadow-radius = 10.5;\n", 9), ("corner-radius = many;\n", 0)):
            self.compositor(text)
            w = self.build("appearance")
            self.assertEqual(app.failed, {})
            self.assertEqual(w["picom:corner-radius"].get_value(), corners)
            self.assertNotIn("picom:animations", w, "it has no rules to turn on")
            self.look(w["preview"])

    def test_undo_covers_the_compositor(self):
        picom = self.compositor()
        w = self.build("appearance")
        w["picom:animations"].set_active(False)
        app.files.clear()                       # as if the window opened now
        with open(picom.path) as f:
            before = f.read()
        w["picom:animations"].set_active(True)
        self.assertEqual(self.value("theme/animateIconify"), "no")
        self.assertTrue(app.toast_undo.get_visible())
        app.widgets["picom:corner-radius"].set_value(3)       # still waiting when it is undone
        app.undo()
        spin()
        with open(picom.path) as f:
            self.assertEqual(f.read(), before)
        self.assertFalse(app.can_undo())
        app.widgets["picom:corner-radius"].set_value(7)
        spin()
        with open(picom.path, "a") as f:
            f.write("# by hand\n")
        app.undo()
        with open(picom.path) as f:
            self.assertIn("# by hand", f.read(), "not ours to undo")

    def test_the_border_follows_the_theme(self):
        mine = os.path.expanduser("~/.themes")
        self.addCleanup(shutil.rmtree, mine, True)
        w = self.build("appearance")
        w["theme:Lumen-Mocha"].clicked()
        spin()
        w["border"].set_value(6)
        spin()
        width = lambda name: lumen_system.border_width([mine], name)
        self.assertEqual(width("Lumen-Mocha"), 6, "in a copy of the user's own")
        w["theme:Lumen-Nord"].clicked()
        spin()
        self.assertEqual(w["border"].get_value(), 1)
        self.assertEqual(width("Lumen-Mocha"), 6, "choosing a theme changes none")
        w["border"].set_value(4)
        w["theme:Lumen-Mocha"].clicked()        # before it was taken
        self.assertEqual(width("Lumen-Mocha"), 4)
        w["theme:Clearlooks"].clicked()
        self.assertFalse(w["border"].get_sensitive())
        w["theme:Lumen-Mocha"].clicked()
        spin()

    def test_only_fonts_that_are_kept_are_offered(self):
        import lumen_pages_look as look

        class Face:
            def __init__(self, text):
                self.text = text

            def describe(self):
                return Pango.FontDescription(self.text)

        def offered(*faces):
            family = type("Family", (), {"list_faces": lambda self: [Face(f) for f in faces]})()
            return [f for f in faces if look.kept_face(family, Face(f))]

        self.assertEqual(offered("A Light", "A", "A Italic", "A Bold", "A Condensed"), ["A", "A Bold"])
        self.assertEqual(offered("B Semi-Condensed", "B Bold Semi-Condensed"), ["B Semi-Condensed", "B Bold Semi-Condensed"])
        self.assertEqual(offered("C Light", "C Semi-Bold"), ["C Light", "C Semi-Bold"])
        self.assertEqual(offered("D Medium Italic"), ["D Medium Italic"])

    def test_a_list_with_nothing_chosen(self):
        w = self.build("appearance")
        cursor = w["xs:/Net/IconThemeName"]
        self.assertEqual(cursor.get_active_text(), "Predeterminado")
        cursor.append("Uno", "Uno")
        cursor.set_active_id("Uno")
        self.assertEqual(cursor.get_active_id(), "Uno")
        self.assertFalse(cursor.set_active_id(""), "there is no way back to none")
        import lumen_store
        self.assertEqual(lumen_store.get("xsettings", "/Net/IconThemeName", ""), "Uno")

    def test_a_page_made_anew_stays_where_it_was(self):
        app.tabs["appearance"] = "theme"
        self.build("appearance")
        app.holder.get_vadjustment().set_value(150)
        self.build("appearance")
        self.assertEqual(app.holder.get_vadjustment().get_value(), 150)
        self.build("windows")
        self.assertEqual(app.holder.get_vadjustment().get_value(), 0)

    def test_minimizing_is_animated_by_lumen_or_the_compositor(self):
        os.makedirs(CONF + "/picom", exist_ok=True)
        with open(os.environ["LUMEN_PREFIX"] + "/share/lumen-wm/setup/picom.conf") as f:
            example = f.read()
        with open(CONF + "/picom/picom.conf", "w") as f:
            f.write(example)
        try:
            w = self.build("appearance")
            own, picom = w["theme/animateIconify"], w["picom:animations"]
            self.assertTrue(picom.get_active())
            self.assertTrue(own.get_active(), "an rc.xml from before: both on")
            self.assertTrue(own.get_sensitive(), "so it can be turned off")
            picom.set_active(False)
            picom.set_active(True)
            self.assertEqual(self.value("theme/animateIconify"), "no")
            self.assertFalse(own.get_sensitive())
            picom.set_active(False)
            self.assertEqual(self.value("theme/animateIconify"), "yes")
            self.assertTrue(own.get_sensitive())
            w = self.build("appearance")       # made anew: the compositor's off, Lumen's on
            self.assertTrue(w["theme/animateIconify"].get_sensitive())
            w["picom:animations"].set_active(True)
            self.assertEqual(self.value("theme/animateIconify"), "no")
        finally:
            os.remove(CONF + "/picom/picom.conf")

    @unittest.skipUnless(shutil.which("lumen-compositor"), "needs lumen-compositor")
    def test_how_strongly_windows_flow_like_silk(self):
        conf = CONF + "/picom/picom.conf"
        os.makedirs(CONF + "/picom", exist_ok=True)
        with open(os.environ["LUMEN_PREFIX"] + "/share/lumen-wm/setup/picom.conf") as f:
            example = f.read()

        def strength():
            spin()
            return lumen_system.Picom(conf).get("wobbly-strength")

        try:
            with open(conf, "w") as f:
                f.write(example)
            w = self.build("appearance")
            silk, slider = w["picom:wobbly-windows"], w["picom:wobbly-strength"]
            self.assertEqual(slider.get_value(), 100)
            self.assertFalse(slider.get_sensitive(), "nothing flows: nothing to set")
            silk.set_active(True)
            self.assertTrue(slider.get_sensitive())
            slider.set_value(45)
            self.assertEqual(strength(), "0.45")
            slider.set_value(200)
            self.assertEqual(strength(), "2.0")
            silk.set_active(False)
            self.assertFalse(slider.get_sensitive())
            for line, shown in (("", 100), ("wobbly-strength = 0.3;", 30), ("wobbly-strength = lots;", 100)):
                with open(conf, "w") as f:
                    f.write(example.replace("wobbly-strength = 1.0;", line))
                self.assertEqual(self.build("appearance")["picom:wobbly-strength"].get_value(), shown, line)
        finally:
            os.remove(conf)

    def test_shadow_blur_and_refraction(self):
        conf = CONF + "/picom/picom.conf"
        os.makedirs(CONF + "/picom", exist_ok=True)
        try:
            with open(conf, "w") as f:
                f.write('shadow = true;\nshadow-radius = 22;\nshadow-offset-x = -22;\nshadow-offset-y = -15;\n'
                        'blur-method = "dual_kawase";\nblur-strength = 6;\nrules = ();\n')
            picom = lumen_system.Picom(conf)
            w = self.build("appearance")
            self.assertEqual(w["picom:blur-refraction"].get_value(), 50, "Lumen's own when it isn't said")
            self.assertEqual([w["picom:blur-refraction-" + k].get_value() for k in ("width", "color")], [48, 30])
            w["picom:blur-refraction-width"].set_value(120)
            w["picom:blur-refraction-color"].set_value(80)
            w["picom:blur-refraction"].set_value(5)
            w["picom:shadow-opacity"].set_value(40)
            w["picom:shadow-radius"].set_value(30)
            spin()
            self.assertEqual([picom.get(k) for k in ("blur-refraction", "shadow-opacity", "shadow-radius")],
                             ["0.05", "0.4", "30"])
            self.assertEqual([picom.get("blur-refraction-" + k) for k in ("width", "color")], ["120", "0.8"])
            self.assertEqual([picom.get("shadow-offset-" + k) for k in "xy"], ["-30", "-23"], "it falls as before")
            w["picom:blur-strength"].set_value(0)
            spin()
            self.assertEqual(picom.get("blur-method"), "none")
            w = self.build("appearance")
            self.assertEqual(w["picom:blur-strength"].get_value(), 0)
            w["picom:blur-strength"].set_value(9)
            spin()
            self.assertEqual((picom.get("blur-method"), picom.get("blur-strength")), ("dual_kawase", "9"))
            self.assertTrue(w["shelf/popupEffects"].get_active())
            w["shelf/popupEffects"].set_active(False)
            spin()
            self.assertEqual(self.value("shelf/popupEffects"), "no")
        finally:
            os.remove(conf)

    def test_opacity(self):
        w = self.open("appearance")
        w["shelf/opacity"].set_value(0)
        w["look:window-opacity"].set_value(35)
        spin()
        self.assertEqual(self.value("shelf/opacity"), "0")
        with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "lumen", "settings.json")) as f:
            self.assertEqual(json.load(f)["look"]["/window-opacity"], 35)

    def test_text_shadow_and_outline(self):
        import lumen_theme
        w = self.open("appearance")
        self.assertFalse(w["shelf/textShadow"].get_active())
        self.assertFalse(w["shelf/textShadowBlur"].get_sensitive())
        self.assertEqual(lumen_theme.theme()["shade"], "none")
        w["shelf/textShadow"].set_active(True)
        self.assertTrue(w["shelf/textShadowBlur"].get_sensitive())
        w["shelf/textShadowDistance"].set_value(3)
        w["shelf/textOutline"].set_active(True)
        w["shelf/textOutlineWidth"].set_value(2)
        w["shelf/textOutlineColor"].set_rgba(Gdk.RGBA(1, 0, 0, 1))
        w["shelf/textOutlineColor"].emit("color-set")
        spin()
        self.assertEqual(self.value("shelf/textShadow"), "yes")
        self.assertEqual(self.value("shelf/textOutlineColor"), "#ff0000")
        how = lumen_theme.theme()["letters"]        # what every program reads
        self.assertEqual(how["shadow"], {"on": True, "color": "#000000", "distance": 3, "blur": 3, "strength": 80})
        self.assertEqual(how["outline"], {"on": True, "color": "#ff0000", "width": 2, "strength": 90})
        self.assertIn("3px 3px 5px rgba(0,0,0,0.80)", lumen_theme.shade("#ffffff", how))
        self.assertEqual(lumen_theme.shade("#401010", how), "none")     # too near to both to help
        import cairo
        icon = cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10)      # icons have the same behind them
        cairo.Context(icon).paint()
        under, pad = lumen_theme.behind(icon, 10, 10, how, (1, 1, 1))
        row = under.get_data()[(pad + 5) * under.get_stride():]
        self.assertEqual(pad, 2 + 3 + 3 + 1)
        self.assertEqual([row[4 * x + 3] > 200 and row[4 * x + 2] > 200 for x in (pad - 2, pad + 11)], [True, True])
        self.assertEqual(row[4 * (pad - 5) + 2], 0, "the outline is two pixels thick")
        self.assertIsNone(lumen_theme.behind(icon, 10, 10, how, (.25, .06, .06)))
        css = Gtk.CssProvider()
        css.load_from_data(("image { -gtk-icon-shadow: %s; }" % lumen_theme.shade("#ffffff", how)).encode())
        css.load_from_data(("label { text-shadow: %s; }" % lumen_theme.shade("#ffffff", how)).encode())
        w["shelf/textShadow"].set_active(False)
        w["shelf/textOutline"].set_active(False)
        spin()
        self.assertEqual(lumen_theme.theme()["shade"], "none")

    def test_taskbar(self):
        w = self.open("taskbar")
        self.assertNotIn("shelf/opacity", w, "it is in Appearance")
        self.assertFalse(w["shelf/usage/enabled"].get_active())
        w["shelf/usage/enabled"].set_active(True)
        self.assertEqual(self.value("shelf/usage/enabled"), "yes")

    def test_a_shortcut_that_is_taken(self):
        self.open("shortcuts")
        page = app.current
        self.assertIn("A-F4", page.used_by("A-F4").key)
        self.assertIsNone(page.used_by("W-C-S-F12"))

    def test_shortcuts_read_like_keys(self):
        w = self.open("shortcuts")
        import lumen_pages_keys as k
        self.assertEqual(k.pretty("C-A-Left"), "Ctrl + Alt + ←")
        self.assertEqual(k.pretty("W-e"), "Super + E")
        self.assertEqual(k.pretty("A-F4 x"), "Alt + F4, X")
        self.assertEqual(w["key:0"].get_tooltip_text(), "Ctrl + Alt + ←")
        self.assertIn("izquierda", k.describe([("GoToDesktop", {"to": "left"})]))

    def test_screens_and_wallpaper_are_one_page(self):
        ids = [p.id for p in lumen_pages.PAGES]
        self.assertNotIn("wallpaper", ids)
        app.show("wallpaper")                    # the old name still leads there
        spin()
        self.assertEqual(app.page_id, "displays")

    def gallery(self):
        for name in os.listdir(WALLS):          # each test starts with the one picture
            if name != "uno.png":
                os.remove(WALLS + "/" + name)
        app.build("displays")
        spin(1)
        return app.widgets

    def test_picking_a_picture_for_one_screen_or_all(self):
        open(os.environ["CALLS"], "w").close()
        w = self.gallery()
        w["target:DP-0"].clicked()
        spin()
        self.assertEqual(w["map"].selected, "DP-0")       # the map says the same
        self.assertIn("DP-0", w["pic-title"].get_text())
        w["pic:0"].clicked()
        spin()
        self.assertIn("--head=1", calls())                # DP-0 is monitor 1
        self.assertNotIn("--head=0", calls())
        w["map"].select("DP-2")
        spin()
        self.assertTrue(w["target:DP-2"].get_active())
        w["target:all"].clicked()
        w["pic:0"].clicked()
        spin()
        self.assertIn("--head=0", calls())
        self.assertIn(WALLS, calls())

    def test_the_gallery_is_the_collection(self):
        w = self.gallery()
        self.assertEqual([os.path.basename(p) for p, b in w["pics"].tiles], ["uno.png"])

    def test_a_chosen_picture_joins_it_and_the_x_takes_it_out(self):
        w = self.gallery()
        new = os.environ["HOME"] + "/Pictures/dos.png"
        w["pics"].add(new)
        spin()
        self.assertTrue(os.path.isfile(WALLS + "/dos.png"))
        self.assertIn(WALLS + "/dos.png", calls())
        app.build("displays")
        spin(1)
        w = app.widgets
        names = [os.path.basename(p) for p, b in w["pics"].tiles]
        w["pics"].add(os.environ["HOME"] + "/Pictures/tres.png")      # no longer shows dos
        spin()
        w["pic-remove:%d" % names.index("dos.png")].clicked()
        spin(1)
        self.assertFalse(os.path.exists(WALLS + "/dos.png"))
        self.assertTrue(os.path.isfile(new))                          # the original stays

    def test_a_picture_in_use_is_not_taken_out(self):
        w = self.gallery()
        w["target:all"].clicked()
        w["pic:0"].clicked()
        spin()
        w["pic-remove:0"].clicked()
        spin()
        self.assertTrue(os.path.isfile(WALLS + "/uno.png"))
        told = [d for d in Gtk.Window.list_toplevels() if isinstance(d, Gtk.MessageDialog) and d.get_visible()]
        self.assertEqual(len(told), 1)
        self.assertTrue(told[0].get_style_context().has_class("settings"), "it wears the app's theme")
        told[0].response(Gtk.ResponseType.CLOSE)
        spin()

    def slow(self):
        """The two pictures' tiles, with every change of the wallpaper taking a moment."""
        w = self.gallery()
        shutil.copy(WALLS + "/uno.png", WALLS + "/otro.png")
        app.build("displays")
        spin(0.5)
        w, real = app.widgets, screens.SESSION.show
        w["target:all"].clicked()

        def show(*args):
            time.sleep(0.8)
            return real(*args)

        patch = unittest.mock.patch.object(screens.SESSION, "show", show)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(spin, 0.3)
        return w["pics"], {os.path.basename(p): b for p, b in w["pics"].tiles}

    def turning(self, pics):
        return [os.path.basename(p) for p, s in pics.spins.items() if s.get_visible()]

    def test_a_dialog_meanwhile_does_not_hold_the_change(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        self.assertEqual(self.turning(pics), ["uno.png"])
        seen = []

        def look():
            seen.append((screens.CHANGE["on"], self.turning(pics)))
            for d in Gtk.Window.list_toplevels():
                if isinstance(d, Gtk.Dialog) and d.get_visible():
                    d.response(Gtk.ResponseType.CANCEL)
            return False

        GLib.timeout_add(1800, look)
        self.assertFalse(app.ask("Something", Gtk.Label(label="else")))
        self.assertEqual(seen, [(False, [])])

    def test_no_picture_goes_on_turning(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        pics.fit.set_active_id("4" if pics.fit.get_active_id() != "4" else "5")
        spin(0.3)
        spin(0.3)
        self.assertFalse(screens.CHANGE["on"] or screens.CHANGE["next"])
        self.assertEqual(self.turning(pics), [])

    def test_an_error_does_not_stop_what_waits(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()

        def bad():
            raise OSError("so it goes")

        pics.in_turn(bad)
        tiles["otro.png"].clicked()
        with unittest.mock.patch.object(app, "error") as told, unittest.mock.patch("traceback.print_exc"):
            spin(0.3)
            spin(0.3)
        self.assertIn("so it goes", told.call_args[0][0])
        self.assertEqual({os.path.basename(p) for p, f in pics.pictures_now().values()}, {"otro.png"})

    def test_apply_can_be_taken_back_while_it_waits(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        pics.map.drop("DP-0", 9000, 0)
        with unittest.mock.patch.object(screens.SESSION, "apply") as applied:
            app.widgets["displays:apply"].clicked()
            self.assertFalse(app.widgets["displays:apply"].get_sensitive())
            app.widgets["displays:reset"].clicked()
            spin(0.3)
            spin(0.3)
        applied.assert_not_called()

    def test_the_fit_of_two_screens_while_it_waits(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        w = app.widgets
        with unittest.mock.patch.object(screens.SESSION, "show", return_value=None) as shown:
            for name, fit in (("DP-0", "4"), ("DP-2", "3")):
                w["target:" + name].clicked()
                w["pic-fit"].set_active_id(fit)
            spin(0.3)
            spin(0.3)
        done = {n: f for call in shown.call_args_list for n, (p, f) in call[0][1].items()}
        self.assertEqual(done, {"DP-0": 4, "DP-2": 3})

    def test_what_is_moved_after_applying_stays(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        spin(0.3)
        pics.map.drop("DP-0", 9000, 0)
        with unittest.mock.patch.object(screens, "keep_or_revert", return_value=True), \
                unittest.mock.patch.object(screens.SESSION, "keep"):
            app.widgets["displays:apply"].clicked()
            while app.widgets["map"] is pics.map:
                Gtk.main_iteration()
            self.assertTrue(screens.CHANGE["on"], "the pictures are being put again")
            app.widgets["map"].drop("DP-0", 9000, 0)
            spin(0.3)
        self.assertTrue(app.widgets["displays:apply"].get_sensitive())
        self.assertEqual(app.widgets["pics"].output("DP-0").x, 3440)
        app.build("displays")

    def test_moved_back_while_it_waits(self):
        pics, tiles = self.slow()
        where = {o.name: (o.x, o.y) for o in pics.outputs}
        tiles["uno.png"].clicked()
        pics.map.drop("DP-0", 9000, 0)
        app.widgets["displays:apply"].clicked()
        for o in pics.outputs:
            o.x, o.y = where[o.name]
        pics.changed()
        spin(0.3)
        self.assertFalse(app.widgets["displays:apply"].get_sensitive(), "there is nothing to apply")

    def test_a_free_picture_does_not_undo_what_was_moved(self):
        pics = self.gallery()["pics"]
        pics.map.drop("DP-0", 9000, 0)
        with unittest.mock.patch.object(screens, "Gallery") as gallery:
            def run():
                shutil.copy(WALLS + "/uno.png", WALLS + "/libre.png")
                return [WALLS + "/libre.png"]
            gallery.return_value.run = run
            app.widgets["pic:gallery"].clicked()
        self.assertEqual([os.path.basename(p) for p, b in app.widgets["pics"].tiles], ["uno.png", "libre.png"])
        self.assertTrue(app.widgets["displays:apply"].get_sensitive())
        self.assertEqual(app.widgets["pics"].output("DP-0").x, 3440)
        app.build("displays")

    def test_a_free_picture_clicked_is_set_at_once(self):
        pics = self.gallery()["pics"]
        with unittest.mock.patch.object(screens, "Gallery") as gallery, \
                unittest.mock.patch.object(screens.Screens, "choose") as choose:
            def run():
                shutil.copy(WALLS + "/uno.png", WALLS + "/puesto.png")
                gallery.call_args.args[2](WALLS + "/puesto.png")
                return [WALLS + "/puesto.png"]
            gallery.return_value.run = run
            app.widgets["pic:gallery"].clicked()
        choose.assert_called_once_with(WALLS + "/puesto.png")
        self.assertEqual([os.path.basename(p) for p, b in pics.tiles].count("puesto.png"), 1)
        os.remove(WALLS + "/puesto.png")
        app.build("displays")

    def test_the_gallery_sets_the_one_clicked_last(self):
        chosen, got = [], {}
        source = lumen_pages_gallery.gallery
        a, b = (source.Picture(n, "page:" + n, "x:" + n, "x:" + n, 3000, 2000, 1, "", "CC0") for n in "ab")
        with unittest.mock.patch.object(source, "look", lambda *x: ([a, b], None)), \
                unittest.mock.patch.object(source, "thumbnail", lambda *x: None), \
                unittest.mock.patch.object(source, "taken", lambda p: got.get(p.name)), \
                unittest.mock.patch.object(source, "take", lambda p, *x: got.setdefault(p.name, "/got/" + p.name)):
            window = lumen_pages_gallery.Gallery(app, 1920, chosen.append)
            window.turn("best")
            spin(0.5)
            first, second = (child.get_child() for child in window.flow.get_children())
            first.clicked()
            spin(0.5)
            self.assertEqual(chosen, ["/got/a"])
            second.clicked()
            spin(0.5)
            self.assertTrue(first.get_sensitive(), "one that is yours can be set again")
            first.clicked()
            spin(0.2)
            self.assertEqual(chosen, ["/got/a", "/got/b", "/got/a"])
            window.closed = True
            for lane in (window.small, window.lists, window.large):
                lane.close()
            window.window.destroy()

    def test_glass_has_its_window_opacity(self):
        import lumen_pages_look
        self.compositor()                   # Lumen's own, to add the rule to
        picom = lumen_pages_look.PICOM
        with open(picom) as f:
            conf = f.read()
        own = os.environ["HOME"] + "/.themes/Lumen-Glass"
        self.build("appearance")
        slider = app.widgets["look:glass-opacity"]
        self.assertFalse(slider.is_visible(), "only for a translucent theme")
        app.widgets["theme:Lumen-Glass"].clicked()
        spin(0.3)
        self.assertEqual(app.cfg.get("theme/name"), "Lumen-Glass")
        self.assertTrue(slider.is_visible())
        self.assertEqual(slider.get_value(), 85)
        with open(picom) as f:
            self.assertEqual(f.read().count("_LUMEN_GLASS"), 1)
        slider.set_value(60)
        app.flush()
        with open(own + "/openbox-3/themerc") as f:
            self.assertIn("window.opacity: 60\n", f.read())
        app.widgets["theme:Lumen-Nord"].clicked()
        spin(0.3)
        self.assertFalse(slider.is_visible())
        app.undo()
        spin(0.5)
        with open(own + "/openbox-3/themerc") as f:
            self.assertIn("window.opacity: 85\n", f.read())
        with open(picom) as f:
            self.assertEqual(f.read(), conf)
        shutil.rmtree(own)

    def test_a_program_that_is_missing_is_not_said_to_have_run(self):
        for page, button in (("notifications", "notify:test"), ("advanced", "raw:reload")):
            self.build(page)
            with unittest.mock.patch("subprocess.Popen", side_effect=OSError("missing")), \
                    unittest.mock.patch.object(app, "error") as told, unittest.mock.patch.object(app, "say") as said:
                app.widgets[button].clicked()
            told.assert_called_once()
            said.assert_not_called()

    def test_a_notice_after_closing(self):
        with unittest.mock.patch.object(app, "closed", True):
            app.busy("late")
        self.assertFalse(app.toast_busy.get_visible())

    def test_one_put_from_elsewhere_is_not_taken_out(self):
        pics, tiles = self.slow()
        tiles["uno.png"].clicked()
        spin(0.3)
        screens.SESSION.show(pics.before, {o.name: (WALLS + "/otro.png", 5) for o in pics.before})
        with unittest.mock.patch.object(app, "error") as told:
            pics.remove(WALLS + "/otro.png")
        told.assert_called_once()
        self.assertTrue(os.path.isfile(WALLS + "/otro.png"))
        pics.looked_at()
        self.assertEqual({os.path.basename(p) for p, f in pics.map.pictures.values()}, {"otro.png"})

    def halves(self):
        """A picture red on the left and blue on the right."""
        path = os.environ["HOME"] + "/halves.png"
        subprocess.run(["convert", "-size", "868x1702", "xc:red", "-size", "3472x1702", "xc:blue", "+append", path],
                       check=True)
        return path

    def colour(self, path, x, y):
        pix = GdkPixbuf.Pixbuf.new_from_file(path)
        at = y * pix.get_rowstride() + x * pix.get_n_channels()
        return tuple(pix.get_pixels()[at:at + 3])

    def spread(self):
        w = self.gallery()
        w["target:span"].clicked()
        spin()
        open(os.environ["CALLS"], "w").close()
        w["pics"].add(self.halves())
        spin(1.5)
        return w

    def crops(self):
        found = {}
        for line in calls().splitlines():
            if line.startswith("nitrogen ") and "--head=" in line:
                head, path = line.split("--head=")[1].split(" ", 1)
                found[int(head)] = path
        return found

    def test_one_picture_spread_across_the_screens(self):
        w = self.spread()
        self.assertIn("repartir", w["pic-title"].get_text())
        self.assertFalse(w["pic-fit"].get_sensitive())        # it always fills
        crops = self.crops()
        self.assertEqual(sorted(crops), [0, 1])
        sizes = {n: GdkPixbuf.Pixbuf.get_file_info(p)[1:] for n, p in crops.items()}
        self.assertEqual(sizes, {0: (3440, 1440), 1: (900, 1600)})        # DP-2, DP-0
        self.assertEqual(self.colour(crops[1], 450, 800), (255, 0, 0))     # the left screen: the left part
        self.assertEqual(self.colour(crops[0], 3000, 700), (0, 0, 255))

    def test_a_part_the_wayland_session_shows_is_not_deleted(self):
        span, record = os.path.dirname(WALLS) + "/span", CONF + "/lumen/wallpaper-wayland.json"
        os.makedirs(span, exist_ok=True)
        for name in ("theirs.png", "nobodys.png"):
            shutil.copy(WALLS + "/uno.png", span + "/" + name)
        with open(record, "w") as f:
            json.dump({"Acme": {"name": "DP-1", "picture": span + "/theirs.png", "fit": 5}}, f)
        self.addCleanup(os.remove, record)
        self.spread()
        self.assertTrue(os.path.isfile(span + "/theirs.png"))
        self.assertFalse(os.path.exists(span + "/nobodys.png"))

    def test_a_spread_picture_is_remembered_and_kept(self):
        w = self.spread()
        kept = WALLS + "/halves.png"
        app.build("displays")
        spin(1)
        w = app.widgets
        self.assertTrue(w["target:span"].get_active())
        names = [os.path.basename(p) for p, b in w["pics"].tiles]
        w["pic-remove:%d" % names.index("halves.png")].clicked()
        spin()
        self.assertTrue(os.path.isfile(kept))       # it is on the screens
        for d in Gtk.Window.list_toplevels():
            if isinstance(d, Gtk.MessageDialog):
                d.destroy()
        w["target:DP-0"].clicked()                  # one screen alone: no longer spread
        spin()
        w["pic:0"].clicked()
        spin()
        app.build("displays")
        spin(1)
        self.assertFalse(app.widgets["target:span"].get_active())

    def test_each_screen_says_which_it_is(self):
        app.build("displays")
        spin(0.5)
        app.widgets["displays:identify"].clicked()
        spin(0.5)
        badges = [w for w in Gtk.Window.list_toplevels() if w.get_name() == "lumen-badge" and w.get_visible()]
        self.assertEqual(len(badges), 2)
        said = {}
        for badge in badges:
            x, y = badge.get_position()
            width, height = badge.get_size()
            said[badge.get_title()] = (x + width // 2, y + height // 2)
        # in the middle of each screen: DP-0 at 0,102 (900x1600), DP-2 at 900,0 (3440x1440)
        self.assertEqual(said, {"1 · DP-0": (450, 902), "2 · DP-2": (2620, 720)})
        spin(3.5)
        self.assertFalse([w for w in Gtk.Window.list_toplevels() if w.get_name() == "lumen-badge"])

    def test_kitty_lives_in_the_taskbar_and_keeps_her_settings(self):
        import lumen_kitty
        toml = os.environ["XDG_CONFIG_HOME"] + "/kitty/config.toml"
        app.build("kitty")
        w = app.widgets
        self.assertFalse(w["kitty:island"].get_active())
        w["kitty:island"].set_active(True)
        spin()
        self.assertTrue(lumen_config.Config(RC).flag("shelf/kitty/enabled"))
        self.assertEqual(lumen_kitty.read(toml)["home"], "island")
        w["kitty:island"].set_active(False)
        spin()
        self.assertFalse(lumen_config.Config(RC).flag("shelf/kitty/enabled"))
        self.assertEqual(lumen_kitty.read(toml)["home"], "floating")
        self.assertTrue(w["kitty:desktop_control"].get_active())
        w["kitty:desktop_control"].set_active(False)
        spin()
        self.assertIs(lumen_kitty.read(toml)["desktop_control"], False)
        self.assertFalse(w["kitty:local"].get_active())
        self.assertEqual(w["kitty:local_model"].get_active_id(), "qwen3.5-4b")
        w["kitty:local"].set_active(True)
        w["kitty:local_model"].set_active_id("qwen3.5-9b")
        spin()
        got = lumen_kitty.read(toml)
        self.assertEqual((got["local"], got["local_model"]), (True, "qwen3.5-9b"))
        remote, mine, own = w["kitty:remote_card"], w["kitty:local_card"], w["kitty:custom_card"]
        self.assertEqual([c.get_visible() for c in (remote, mine, own)], [False, True, False])
        w["kitty:local_model"].set_active_id("custom")
        spin()
        self.assertTrue(own.get_visible())
        w["kitty:local_path"].set_text("/m/mio.gguf")
        w["kitty:local_path"].emit("activate")
        w["kitty:local_mmproj"].set_text("/m/mmproj.gguf")
        w["kitty:local_mmproj"].emit("activate")
        spin()
        got = lumen_kitty.read(toml)
        self.assertEqual((got["local_model"], got["local_path"], got["local_mmproj"]),
                         ("custom", "/m/mio.gguf", "/m/mmproj.gguf"))
        w["kitty:local"].set_active(False)
        spin()
        self.assertEqual([c.get_visible() for c in (remote, mine, own)], [True, False, False])
        w["kitty:stop_key"].set_text("ctrl+alt+k")
        w["kitty:stop_key"].emit("activate")
        w["kitty:max_steps"].set_value(30)
        spin(1)
        got = lumen_kitty.read(toml)
        self.assertEqual((got["stop_key"], got["max_steps"]), ("ctrl+alt+k", 30))

    def work_on(self):
        app.build("work")
        spin(0.4)
        if not app.widgets["work:enabled"].get_active():
            app.widgets["work:enabled"].set_active(True)
            spin(1)
        return app.widgets

    def test_the_work_environment_is_turned_on_and_off(self):
        import lumen_work
        w = self.work_on()
        cfg = lumen_config.Config(RC)
        self.assertTrue(lumen_work.enabled(cfg))
        with open(CONF + "/lumen/menu.xml") as f:
            self.assertIn('id="work-menu"', f.read())
        w["work:enabled"].set_active(False)
        spin(1)
        self.assertFalse(lumen_work.enabled(lumen_config.Config(RC)))
        with open(CONF + "/lumen/menu.xml") as f:
            self.assertNotIn('id="work-menu"', f.read())
        self.assertNotIn("work:open", app.widgets)          # nothing to set while it is off

    def test_what_the_work_environment_opens_and_when(self):
        import lumen_work
        w = self.work_on()
        w["work:app:web"].set_active(True)
        w["work:app:slack"].set_active(False)
        spin()
        open(os.environ["CALLS"], "w").close()
        w["work:day:6"].set_active(True)
        w["work:from"].set_active_id("0830")
        spin()
        values = lumen_work.read_conf(CONF + "/lumen/work.conf")
        self.assertEqual(values["APPS"].split(), ["teams", "web"])
        self.assertEqual((values["DAYS"], values["FROM"]), ("123456", "0830"))
        self.assertIn("systemctl --user daemon-reload", calls())
        w["work:open"].clicked()
        spin()
        self.assertIn("work open", calls())

    def test_the_mark_colour_reaches_the_rules(self):
        w = self.work_on()
        color = Gdk.RGBA()
        color.parse("#00aa00")
        w["work:color"].set_rgba(color)
        w["work:color"].emit("color-set")
        spin()
        marks = {r.get("mark") for r in lumen_config.Config(RC).rules() if r.get("mark")}
        self.assertEqual(marks, {"#00aa00"})

    def test_dragging_a_screen_in_the_map(self):
        app.build("displays")
        spin(1)
        m = app.widgets["map"]
        self.assertEqual(m.selected, "DP-2")     # the main one, to begin with
        self.assertFalse(app.widgets["displays:apply"].get_sensitive())
        m.drop("DP-0", 4500, 0)
        spin()
        self.assertTrue(app.widgets["displays:apply"].get_sensitive())
        self.assertNotIn("xrandr --output", calls().split("--listmonitors")[-1])

    def test_a_kept_arrangement_is_for_the_next_x11_session(self):
        asked, screens.keep_or_revert = screens.keep_or_revert, lambda app: self.answer
        script, start = CONF + "/lumen/monitors.sh", CONF + "/lumen/autostart"
        try:
            for self.answer in (False, True):
                app.build("displays")
                spin(1)
                app.widgets["map"].drop("DP-0", 4500, 0)
                app.widgets["displays:apply"].clicked()
                spin()
                self.assertEqual(os.path.exists(script), self.answer)
            with open(script) as f:
                self.assertIn("--output DP-0 --mode 1600x900 --rate 60.00 --rotate left --pos 3440x", f.read())
            with open(start) as f:
                self.assertIn("monitors.sh", f.read())
        finally:
            screens.keep_or_revert = asked
            for path in (script, start):
                if os.path.exists(path):
                    os.remove(path)

    def test_a_picture_of_the_other_session_is_not_taken_out(self):
        record = CONF + "/lumen/wallpaper-wayland.json"
        with open(record, "w") as f:
            f.write('{"a": {"name": "DP-1", "picture": "%s", "fit": 5}}' % (WALLS + "/uno.png"))
        try:
            if os.path.exists(screens.SESSION.RECORD):      # it is not this one's as well
                os.remove(screens.SESSION.RECORD)
            w = self.gallery()
            w["pic-remove:0"].clicked()
            spin()
            self.assertTrue(os.path.isfile(WALLS + "/uno.png"))
            told = [d for d in Gtk.Window.list_toplevels() if isinstance(d, Gtk.MessageDialog) and d.get_visible()]
            self.assertIn("Wayland", told[0].get_property("text"))
            told[0].response(Gtk.ResponseType.CLOSE)
            spin()
        finally:
            os.remove(record)

    def test_the_lists_of_what_starts(self):
        for name, text in (("autostart", "xcape &\n"), ("autostart.wayland", "")):
            with open(CONF + "/lumen/" + name, "w") as f:
                f.write(text)
        try:
            w = self.build("startup")           # one from before there were three: X11's
            self.assertNotIn("start:script:autostart.x11", w)
            self.assertTrue(w["start:script:autostart"].get_editable())
            w["start:script:autostart.wayland"].get_buffer().set_text("foot &\n")
            w["start:save:autostart.wayland"].clicked()
            with open(CONF + "/lumen/autostart.wayland") as f:
                self.assertEqual(f.read(), "foot &\n")
            open(CONF + "/lumen/autostart.x11", "w").close()
            w = self.build("startup")
            self.assertIn("start:script:autostart.x11", w)
        finally:
            for name in ("autostart", "autostart.x11", "autostart.wayland"):
                if os.path.exists(CONF + "/lumen/" + name):
                    os.remove(CONF + "/lumen/" + name)

    def test_what_is_set_for_every_pointer_is_shown(self):
        import lumen_store
        self.assertFalse(self.build("input")["pointer:left"].get_active())
        lumen_store.set("pointers", "/Default/RightHanded", "bool", False)
        self.assertTrue(self.build("input")["pointer:left"].get_active())

    def look(self, widget):
        """What a preview paints."""
        spin()
        size = widget.get_allocation()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size.width, size.height)
        widget.draw(cairo.Context(surface))
        surface.flush()
        return bytes(surface.get_data())

    def test_the_pages_show_what_they_set(self):
        for page in ("appearance", "windows", "desktops", "taskbar", "mouse", "input", "sound", "bluetooth",
                     "power", "notifications"):
            with self.subTest(page=page):
                app.build(page)
                spin(0.6)
                self.assertEqual(errors, [])
                preview = app.widgets["preview"]
                self.assertGreater(preview.get_allocated_height(), 90)
                self.assertGreater(len(set(self.look(preview))), 8, "something is painted")

    def changes(self, page, key, function):
        app.build(page)
        spin(0.6)
        before = self.look(app.widgets["preview"])
        function(app.widgets[key])
        spin(0.6)
        self.assertNotEqual(before, self.look(app.widgets["preview"]), key)

    def test_the_previews_follow_the_controls(self):
        self.changes("windows", "snap/gap", lambda w: w.set_value(60))
        self.changes("appearance", "theme/buttonSize", lambda w: w.set_active_id("24"))
        self.changes("taskbar", "shelf/clock", lambda w: w.set_active_id("%H:%M:%S"))
        self.changes("appearance", "shelf/menuRadius", lambda w: w.set_value(32))
        self.changes("power", "power:blank-on-ac", lambda w: w.set_value(90))
        self.changes("sound", "volume:38", lambda w: w.set_value(130))

    def test_clicking_the_drawn_mouse_looks_for_that_button(self):
        app.build("mouse")
        spin(0.6)
        app.widgets["preview"].pick("Right")
        self.assertEqual(app.widgets["search"].get_text(), "Right")

    def test_the_drawn_mouse_reads_shared_contexts(self):
        app.build("mouse")
        app.cfg.add_mousebind("Titlebar Top Bottom", "Right", "Press", [("ShowMenu", {"menu": "client-menu"})])
        app.build("mouse")
        spin(0.6)
        self.assertIn("menú de la ventana", app.widgets["mouse-says"]("Right"))

    def test_a_desktop_card_takes_you_there(self):
        app.build("desktops")
        spin(0.6)
        app.widgets["preview"].pick(1)
        spin(1)
        out = subprocess.run(["xprop", "-root", "_NET_CURRENT_DESKTOP"], capture_output=True, text=True).stdout
        self.assertEqual(out.split()[-1], "1")
        subprocess.run(["xdotool", "set_desktop", "0"])

    def test_rows_of_programs_have_icons(self):
        for page in ("startup", "defaults", "shortcuts"):
            with self.subTest(page=page):
                app.build(page)
                spin(0.3)
                self.assertGreater(app.icons, 0)

    def test_the_sidebar_is_grouped(self):
        heads = [r.get_header() for r in app.list.get_children() if r.get_header()]
        self.assertEqual(len(heads), 4)
        self.assertEqual(len(app.list.get_children()), 13)

    def selected(self):
        return app.list.get_selected_row().family

    def test_pages_that_go_together(self):
        for first, others in (("windows", ("desktops", "rules")), ("input", ("shortcuts", "mouse")),
                              ("defaults", ("startup",))):
            app.members.clear()
            app.show(first)
            for other in others:
                app.widgets["section:" + other].set_active(True)
                spin(0.4)
                self.assertEqual(app.page_id, other)
                self.assertTrue(app.widgets["section:" + other].get_active())
                self.assertIn(other, [p.id for p in self.selected().pages])
            family = app.pages[first].family
            app.show("sound")
            self.assertEqual(self.selected().pages[0].id, "sound")
            app.list.select_row(next(r for r in app.list.get_children() if r.family is family))
            self.assertEqual(app.page_id, others[-1], "where it was left")
        app.show("shortcuts")           # as menus of before ask for it
        self.assertEqual(app.page_id, "shortcuts")

    def test_search_goes_to_the_page_of_a_family(self):
        self.addCleanup(app.search.set_text, "")
        for words, page in (("atajos", "shortcuts"), ("escritorios", "desktops"), ("autoarranque", "startup")):
            self.open("sound")
            app.members.clear()
            app.search.set_text(words)
            app.search.emit("activate")
            self.assertEqual(app.page_id, page, words)
        self.open("windows")            # already in the family, on another page
        app.search.set_text("reglas")
        app.search.emit("activate")
        self.assertEqual(app.page_id, "rules")
        self.open("sound")              # in the fold of a page without tabs
        app.members.clear()
        app.search.set_text("foco")
        app.search.emit("activate")
        self.assertEqual((app.page_id, app.widgets["more:"].get_expanded()), ("windows", True))
        app.unfolded.clear()

    def test_a_click_on_a_result_of_the_family_on_show(self):
        self.addCleanup(app.search.set_text, "")
        self.open("windows")
        app.search.set_text("escritorios")
        app.list.emit("row-activated", app.list.get_selected_row())
        self.assertEqual(app.page_id, "desktops")

    def test_undoing_the_double_click_time(self):
        import lumen_store
        app.build("input")
        app.undo()                      # what other tests changed
        was = app.widgets["pointer:double"].get_value()
        self.open("input")["pointer:double"].set_value(777)
        spin(0.6)
        app.undo()
        self.assertEqual(app.widgets["pointer:double"].get_value(), was)
        self.assertEqual(int(lumen_store.get("xsettings", "/Net/DoubleClickTime", 0)), was)

    def test_one_double_click_time(self):
        import lumen_store
        self.open("input")["pointer:double"].set_value(350)
        self.assertEqual(self.value("mouse/doubleClickTime"), "350")
        self.assertEqual(int(lumen_store.get("xsettings", "/Net/DoubleClickTime", 0)), 350)

    def test_how_the_wallpaper_changes(self):
        import lumen_transition
        app.build("displays")
        self.assertEqual(app.widgets["pic-change"].get_active_id(), "water")
        app.widgets["pic-change"].set_active_id("none")
        self.assertIsNone(lumen_transition.chosen())
        app.widgets["pic-change"].set_active_id("sweep")
        self.assertEqual(lumen_transition.chosen(), "sweep")
        app.build("displays")
        self.assertEqual(app.widgets["pic-change"].get_active_text(), "Barrido")
        app.widgets["pic-change"].set_active_id("water")

    def test_a_pressed_button_looks_so(self):
        for suggested in (False, True):
            window, looks = Gtk.OffscreenWindow(), []
            window.get_style_context().add_class("settings")
            button = app.button("", "Button", lambda: None, suggested)
            window.add(button)
            window.show_all()
            for state in (0, Gtk.StateFlags.PRELIGHT, Gtk.StateFlags.PRELIGHT | Gtk.StateFlags.ACTIVE):
                button.set_state_flags(state, True)
                spin(0.4)
                looks.append(window.get_pixbuf().get_pixels())
            self.assertEqual(len(set(looks)), 3, "at rest, under the mouse and pressed")
            window.destroy()

    def test_the_wallpaper_by_itself(self):
        import lumen_wallpapers
        app.build("displays")
        w = app.widgets
        self.assertFalse(w["pic-turn"].get_active())
        w["pic-turn"].set_active(True)
        self.assertEqual(lumen_wallpapers.every(), 600)
        w["pic-turn-unit"].set_active_id("1")
        w["pic-turn-every"].set_value(45)
        app.flush()
        self.assertEqual(lumen_wallpapers.every(), 45)
        app.build("displays")
        w = app.widgets
        self.assertEqual((w["pic-turn-every"].get_value(), w["pic-turn-unit"].get_active_text()), (45, "segundos"))
        w["pic-turn"].set_active(False)
        self.assertEqual(lumen_wallpapers.every(), 0)

    def test_the_whole_sidebar_fits_the_window(self):
        app.show("appearance")
        spin(0.3)
        adjustment = app.list.get_ancestor(Gtk.ScrolledWindow).get_vadjustment()
        self.assertLessEqual(adjustment.get_upper(), adjustment.get_page_size())

    def test_every_page_says_what_it_is_for(self):
        for page in lumen_pages.PAGES:
            with self.subTest(page=page.id):
                app.build(page.id)
                spin(0.1)
                self.assertGreater(len(app.about.get_text()), 10)

    def test_a_change_says_it_was_saved_and_can_be_undone(self):
        app.build("windows")
        spin(0.3)
        app.toast.set_reveal_child(False)
        before = self.value("snap/gap")
        app.widgets["snap/gap"].set_value(23)
        spin()
        self.assertTrue(app.toast.get_reveal_child())
        self.assertTrue(app.toast_undo.get_visible())
        if os.environ.get("SHOTS"):
            subprocess.run(["import", "-window", "root", "%s/toast.png" % os.environ["SHOTS"]])
        app.toast_undo.clicked()
        spin()
        self.assertEqual(self.value("snap/gap"), before)

    def test_actions_read_as_words(self):
        import lumen_pages_keys as keys
        self.assertEqual(keys.describe([("Lower", {}), ("FocusToBottom", {}), ("FocusFallback", {})]),
                         "Enviar al fondo")
        self.assertEqual(keys.describe([("ShowMenu", {"menu": "client-menu"})]), "Abrir el menú de la ventana")
        self.assertEqual(keys.describe([("Unshade", {})]), "Desenrollar")
        self.assertEqual(keys.click_name("A-Left", "Drag"), "Alt + arrastrar con el botón izquierdo")
        self.assertEqual(keys.click_name("Up", "Click"), "Rueda hacia arriba")
        self.assertEqual(keys.context_name("Titlebar Top Right Bottom Left TLCorner BRCorner"),
                         "Barra de título, bordes y esquinas")

    def test_fonts_icons_and_clock_are_chosen_from_a_list(self):
        app.build("taskbar")
        spin(0.3)
        for key in ("shelf/font", "shelf/iconTheme", "shelf/clock", "shelf/date"):
            self.assertIsInstance(app.widgets[key], Gtk.ComboBoxText, key)
        self.assertGreater(len(app.widgets["shelf/font"].get_model()), 1)
        app.widgets["shelf/date"].set_active_id("%Y-%m-%d")
        self.assertEqual(self.value("shelf/date"), "%Y-%m-%d")

    def test_sound(self):
        w = self.open("sound")
        w["volume:38"].set_value(70)
        spin()
        self.assertIn("wpctl set-volume 38 0.70", calls())

    def test_pointer_settings_go_to_each_device(self):
        w = self.open("input")
        w["pointer:speed"].set_value(7)
        w["pointer:natural"].set_active(True)
        spin()
        import lumen_store
        saved = lumen_store.values("pointers")
        self.assertEqual(saved["/Xvfb_mouse/Acceleration"], 7)
        self.assertEqual(saved["/Xvfb_mouse/ReverseScrolling"], True)
        self.assertNotIn("/Default/Acceleration", saved)

    def test_searching_shortcuts_shows_the_matching_rows(self):
        w = self.open("shortcuts")
        w["search"].set_text("alt + f4")
        spin()
        i = [b.key for b in app.cfg.keybinds()].index("A-F4")
        self.assertTrue(w["key:%d" % i].get_mapped())
        self.assertFalse(w["key:0"].get_mapped())

    def test_a_silent_bluetooth_does_not_freeze_the_window(self):
        flag = os.environ["SLOW"]
        open(flag, "w").close()
        try:
            start = time.time()
            app.show("bluetooth")
            self.assertLess(time.time() - start, 1)
        finally:
            os.remove(flag)
        spin(3)

    def test_the_pins_of_the_pins_file(self):
        pins = CONF + "/lumen/pins"
        with open(pins, "w") as f:
            f.write("Uno|a|uno|Uno\nDos|b|dos|Dos\n")
        app.cfg.set("shelf/pinsFile", pins)
        app.cfg.set("shelf/pinsFile", pins)
        app.build("taskbar")            # it may be the page on show already
        spin(0.3)
        app.widgets["pins:remove:0"].clicked()
        spin()
        with open(pins) as f:
            self.assertEqual(f.read().splitlines()[-1], "Dos|b|dos|Dos")
        self.assertNotIn("Uno|", open(pins).read())

    def test_advanced_refuses_a_broken_file(self):
        w = self.open("advanced")
        before = open(RC).read()
        w["raw"].get_buffer().set_text("<openbox_config>")
        w["raw:save"].clicked()
        spin(0.3)
        self.assertEqual(open(RC).read(), before)

    def test_undo(self):
        w = self.open("windows")
        w["snap/gap"].set_value(30)
        spin()
        app.undo()
        self.assertEqual(open(RC).read(), app.cfg.opened)

# PART=1/2: only the first half of the cases, to run the halves side by side
part, parts = (int(n) for n in os.environ.get("PART", "1/1").split("/"))
names = ["Case." + n for n in unittest.TestLoader().getTestCaseNames(Case)][part - 1::parts]
r = unittest.main(argv=["ui"] + names, exit=False).result
sys.exit(not r.wasSuccessful())
