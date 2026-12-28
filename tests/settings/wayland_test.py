"""Lumen Settings in a Wayland session: what it changes there, and that the X11 session's files stay as they are."""
import json, os, subprocess, sys, tempfile, time, unittest
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import GdkPixbuf, GLib, Gtk

PREFIX = sys.argv[1]
sys.path.insert(0, PREFIX + "/share/lumen-wm")
import lumen_config, lumen_store, lumen_transition, lumen_ui
import lumen_pages, lumen_pages_screens as screens

CONF, DATA = os.environ["XDG_CONFIG_HOME"], os.environ["XDG_DATA_HOME"]
WALLS = DATA + "/lumen-wm/wallpapers"
ONE, TWO = "HEADLESS-1", "HEADLESS-2"

def spin(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end or time.time() < end + 10 and screens.CHANGE["on"]:       # what was begun ends
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.01)

def x11_files():
    found = {}
    for path in ("lumen/monitors.sh", "lumen/autostart", "nitrogen/bg-saved.cfg"):
        with open(CONF + "/" + path) as f:
            found[path] = f.read()
    found["span"] = sorted(os.listdir(DATA + "/lumen-wm/span"))
    found["others"] = os.path.exists(CONF + "/lumen/autostart.x11")
    return found

def calls():
    try:
        with open(os.environ["CALLS"]) as f:
            return f.read()
    except OSError:
        return ""

def monitors():
    text = subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True).stdout
    return {o["name"]: o for o in json.loads(text)}

errors = []
sys.excepthook = lambda *a: errors.append(a[1])
before = x11_files()
subprocess.run(["wlr-randr", "--output", ONE, "--custom-mode", "1000x860", "--transform", "normal", "--pos", "0,0",
                "--output", TWO, "--custom-mode", "1280x860", "--transform", "normal", "--pos", "1000,0"], check=True)
lumen_store.set("look", lumen_transition.KEY, "string", "none")
app = lumen_ui.App(lumen_config.Config(CONF + "/lumen/rc.xml"), lumen_pages.PAGES)
app.window.show_all()
spin()

class Case(unittest.TestCase):
    def setUp(self):
        del errors[:]

    def tearDown(self):
        self.assertEqual(errors, [])
        self.assertEqual(x11_files(), before, "the X11 session's files")
        self.assertEqual(calls(), "", "no X11 program was run")

    def build(self, page):
        app.build(page)
        spin()
        self.assertEqual(app.failed, {})
        return app.widgets

    def colours(self, *points):
        """What is on the screens there, with the window out of the way."""
        app.window.hide()
        spin(0.5)
        with tempfile.NamedTemporaryFile(suffix=".png") as f:
            subprocess.run(["grim", f.name], check=True)
            pix = GdkPixbuf.Pixbuf.new_from_file(f.name)
        app.window.show()
        spin(0.3)
        data, line, n = pix.get_pixels(), pix.get_rowstride(), pix.get_n_channels()
        return [tuple(data[y * line + x * n:][:3]) for x, y in points]

    def test_every_tab_of_appearance(self):
        w = self.build("appearance")
        self.assertIn("picom:wobbly-windows", w)
        self.assertNotIn("picom:smooth-move", w, "lumen-wm has none on Wayland")
        for child in w["tabs"].get_children():
            w["tabs"].set_visible_child(child)
            spin(0.2)
            self.assertTrue(child.get_mapped())

    def test_every_page_builds(self):
        for page in lumen_pages.PAGES:
            with self.subTest(page=page.id):
                self.build(page.id)
                if os.environ.get("SHOTS"):
                    subprocess.run(["grim", "%s/%s-%s.png" % (os.environ["SHOTS"], os.environ["GDK_BACKEND"], page.id)])

    def test_what_cannot_be_set_yet_is_only_shown(self):
        w = self.build("input")
        for key in ("pointer:speed", "pointer:left", "pointer:natural", "keyboard:layout", "keyboard:delay",
                    "keyboard:rate", "keyboard:numlock"):
            self.assertFalse(w[key].get_sensitive(), key)
        w = self.build("desktops")
        self.assertFalse(w["desktops/number"].get_sensitive())
        self.assertFalse(w["names:0"].get_sensitive())
        self.assertIsNone(w["preview"].picked)
        self.build("displays")["map"].select(ONE)
        self.assertFalse(app.widgets["primary:" + ONE].get_sensitive())

    def arrange(self, answer, change):
        asked, screens.keep_or_revert = screens.keep_or_revert, lambda app: seen.append(monitors()) or answer
        seen = []
        try:
            w = self.build("displays")
            self.assertFalse(w["displays:apply"].get_sensitive())
            change(w)
            self.assertTrue(w["displays:apply"].get_sensitive())
            w["displays:apply"].clicked()
            spin()
        finally:
            screens.keep_or_revert = asked
        return seen[0]

    def test_an_arrangement_is_kept_or_goes_back(self):
        start = monitors()
        turn = lambda w: w["turn:" + ONE].set_active_id("left")
        shown = self.arrange(False, lambda w: (w["map"].select(ONE), turn(app.widgets)))
        self.assertEqual(shown[ONE]["transform"], "90")
        self.assertEqual(shown[TWO]["position"]["x"], 860)
        self.assertEqual(monitors(), start, "it went back")
        self.arrange(True, lambda w: w["map"].drop(TWO, -1300, 0))
        now = monitors()
        self.assertEqual((now[TWO]["position"]["x"], now[ONE]["position"]["x"]), (0, 1280))
        with open(os.environ["XDG_STATE_HOME"] + "/lumen/outputs") as f:
            self.assertIn("position=1280,0", f.read(), "lumen-wm keeps it")
        self.arrange(True, lambda w: w["map"].drop(ONE, -1100, 0))

    def test_the_question_goes_back_by_itself(self):
        start = monitors()
        w = self.build("displays")
        asked = screens.keep_or_revert
        screens.keep_or_revert = lambda app: asked(app, seconds=1)
        try:
            w["map"].drop(TWO, -1300, 0)
            app.widgets["displays:apply"].clicked()
            spin()
        finally:
            screens.keep_or_revert = asked
        self.assertEqual(monitors(), start)

    def tile(self, name):
        i = [os.path.basename(p) for p, b in app.widgets["pics"].tiles].index(name)
        app.widgets["pic:%d" % i].clicked()
        spin(0.3)

    def test_a_picture_for_each_or_one_across(self):
        w = self.build("displays")
        w["target:all"].clicked()
        self.tile("uno.png")
        self.assertEqual(self.colours((500, 50), (1400, 50)), [(255, 0, 0), (255, 0, 0)])
        w["target:" + TWO].clicked()
        self.tile("dos.png")
        self.assertEqual(self.colours((500, 50), (1400, 50)), [(255, 0, 0), (0, 0, 255)])
        w = self.build("displays")
        self.assertEqual({n: os.path.basename(p) for n, (p, f) in w["map"].pictures.items()}, {ONE: "uno.png", TWO: "dos.png"})
        w["target:span"].clicked()
        self.tile("dos.png")
        self.assertEqual(self.colours((500, 50), (1400, 50)), [(0, 0, 255), (0, 0, 255)])
        self.assertEqual(len([n for n in os.listdir(DATA + "/lumen-wm/span-wayland") if n.endswith(".png")]), 2)
        self.assertTrue(self.build("displays")["target:span"].get_active())

    def seen_while(self, change):
        """The colours of a place in the first screen meanwhile."""
        app.window.hide()
        self.addCleanup(app.window.show)
        spin(0.5)
        with tempfile.TemporaryDirectory() as d:
            shots = subprocess.Popen(["sh", "-c", 'i=1000; while [ ! -e %s/end ]; do grim -g "300,60 4x4" %s/$i.png; '
                                      'i=$((i + 1)); done' % (d, d)], stderr=subprocess.DEVNULL)
            change()
            spin(0.3)
            open(d + "/end", "w").close()
            shots.wait()
            return [tuple(GdkPixbuf.Pixbuf.new_from_file(d + "/" + name).get_pixels()[:3])
                    for name in sorted(os.listdir(d)) if name.endswith(".png")]

    def test_the_change_is_animated(self):
        self.addCleanup(lumen_store.set, "look", lumen_transition.KEY, "string", "none")
        w = self.build("displays")
        w["target:all"].clicked()
        for effect in lumen_transition.EFFECTS:
            lumen_store.set("look", lumen_transition.KEY, "string", "none")
            self.tile("uno.png")
            lumen_store.set("look", lumen_transition.KEY, "string", effect)
            seen = self.seen_while(lambda: self.tile("dos.png"))
            self.assertEqual((seen[0], seen[-1]), ((255, 0, 0), (0, 0, 255)), effect)
            if effect == "water":       # it is lit, and bends what is seen
                self.assertGreater(len(set(seen)), 5)
                continue
            blue = [c[2] for c in seen]
            self.assertEqual(blue, sorted(blue), "it never goes back: " + effect)
            self.assertTrue(all(abs(r + b - 255) <= 2 and not g for r, g, b in seen), "nothing else is seen: " + effect)
            if effect == "fade":
                self.assertGreater(len(set(seen)), 5)
        left = subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "lumen_transition"], capture_output=True, text=True)
        self.assertEqual(left.stdout, "", "it is gone")

    def test_a_click_is_seen_at_once(self):
        w = self.build("displays")
        w["target:all"].clicked()
        self.tile("uno.png")
        pics, seen, longest, last = app.widgets["pics"], [], [0], [time.monotonic()]
        path = next(p for p, b in pics.tiles if p.endswith("dos.png"))

        def look():
            now = time.monotonic()
            longest[0], last[0] = max(longest[0], now - last[0]), now
            seen.append((pics.spins[path].get_visible(), app.toast_busy.get_visible()))
            return True

        w["target:span"].clicked()
        source = GLib.timeout_add(10, look)
        last[0] = time.monotonic()
        next(b for p, b in pics.tiles if p == path).clicked()
        spin(0.3)
        GLib.source_remove(source)
        self.assertTrue(seen[0][0], "its picture turns")
        self.assertTrue(any(toast for tile, toast in seen), "and it is said")
        self.assertLess(longest[0], 0.3, "the window goes on")
        self.assertFalse(pics.spins[path].get_visible() or app.toast_busy.get_visible(), "until it is done")

    def test_what_is_asked_during_a_change_comes_after_it(self):
        self.addCleanup(lumen_store.set, "look", lumen_transition.KEY, "string", "none")
        w = self.build("displays")
        w["target:all"].clicked()
        self.tile("uno.png")
        w["pic-fit"].set_active_id("5")
        lumen_store.set("look", lumen_transition.KEY, "string", "fade")

        def meanwhile(what):
            """Clicks dos.png, and does that while it changes."""
            GLib.timeout_add(300, lambda: what() and False)
            i = [os.path.basename(p) for p, b in app.widgets["pics"].tiles].index("dos.png")
            app.widgets["pic:%d" % i].clicked()
            spin(3)

        def record():
            return {n: (os.path.basename(p), f) for n, (p, f) in app.widgets["pics"].pictures_now().items()}

        meanwhile(lambda: w["pic-fit"].set_active_id("3"))
        self.assertEqual(record(), {ONE: ("dos.png", 3), TWO: ("dos.png", 3)})
        w["pic-fit"].set_active_id("5")
        spin(2)
        w["target:" + ONE].clicked()
        self.tile("uno.png")
        spin(2)
        w["target:" + TWO].clicked()
        self.tile("uno.png")
        spin(2)
        w["target:" + ONE].clicked()

        def anew():
            app.build("displays")
            app.widgets["target:" + TWO].clicked()
            i = [os.path.basename(p) for p, b in app.widgets["pics"].tiles].index("dos.png")
            app.widgets["pic:%d" % i].clicked()

        meanwhile(anew)
        self.assertEqual({n: p for n, (p, f) in record().items()}, {ONE: "dos.png", TWO: "dos.png"})
        self.assertEqual({os.path.basename(p) for p, f in app.widgets["map"].pictures.values()}, {"dos.png"})

    def test_there_is_no_gap_when_it_changes(self):
        w = self.build("displays")
        w["target:all"].clicked()
        self.tile("uno.png")
        app.window.hide()
        self.addCleanup(app.window.show)
        spin(0.5)
        with tempfile.TemporaryDirectory() as d:
            shots = subprocess.Popen(["sh", "-c", 'i=0; while [ $i -lt 60 ]; do grim -g "940,60 4x4" %s/$i.png; '
                                      'i=$((i + 1)); done' % d], stderr=subprocess.DEVNULL)
            time.sleep(0.2)
            for name in ("dos.png", "uno.png", "dos.png"):
                self.tile(name)
            shots.wait()
            seen = set()
            for name in os.listdir(d):
                seen.add(tuple(GdkPixbuf.Pixbuf.new_from_file(d + "/" + name).get_pixels()[:3]))
        self.assertLessEqual(seen, {(255, 0, 0), (0, 0, 255)})
        self.assertEqual(len(seen), 2)

    def test_a_picture_of_x11_is_not_taken_out(self):
        w = self.build("displays")
        w["target:all"].clicked()
        self.tile("dos.png")
        i = [os.path.basename(p) for p, b in w["pics"].tiles].index("uno.png")
        w["pic-remove:%d" % i].clicked()
        spin()
        self.assertTrue(os.path.isfile(WALLS + "/uno.png"))
        told = [d for d in Gtk.Window.list_toplevels() if isinstance(d, Gtk.MessageDialog) and d.get_visible()]
        self.assertIn("X11", told[0].get_property("text"))
        told[0].response(Gtk.ResponseType.CLOSE)
        spin()

    def test_each_screen_says_which_it_is(self):
        identify = self.build("displays")["displays:identify"]
        if os.environ["GDK_BACKEND"] == "wayland":
            self.assertFalse(identify.get_sensitive(), "its windows cannot be placed")
            return
        identify.clicked()
        spin(1)
        badges = [b for b in Gtk.Window.list_toplevels() if b.get_name() == "lumen-badge" and b.get_visible()]
        self.assertEqual(sorted(b.get_title() for b in badges), ["1 · " + ONE, "2 · " + TWO])
        if os.environ.get("SHOTS"):
            subprocess.run(["grim", "%s/%s-identify.png" % (os.environ["SHOTS"], os.environ["GDK_BACKEND"])])
        spin(3.5)

    def test_the_x11_list_is_only_read(self):
        w = self.build("startup")
        self.assertFalse(w["start:script:autostart"].get_editable())
        self.assertFalse(w["start:save:autostart"].get_sensitive())
        self.assertTrue(w["start:script:autostart.wayland"].get_editable())

r = unittest.main(argv=["wayland"] + sys.argv[2:], exit=False).result
app.window.destroy()
sys.exit(not r.wasSuccessful())
