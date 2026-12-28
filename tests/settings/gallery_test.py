"""The gallery of free pictures, with a server of its own in place of Wikimedia Commons."""
import http.server, json, os, sys, tempfile, threading, time, unittest, unittest.mock, urllib.error, urllib.parse

HOME = tempfile.mkdtemp()
os.environ.update(XDG_DATA_HOME=HOME + "/data", XDG_CACHE_HOME=HOME + "/cache", XDG_CONFIG_HOME=HOME + "/config")
sys.path.insert(0, os.path.join(os.environ.get("LUMEN_PREFIX", "/usr/local"), "share/lumen-wm"))
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

asked, status, answer = [], [200], [None]       # answer: what the API says instead of what it should


def png(w, h):
    pix = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    pix.fill(0x3366ffff)
    return bytes(pix.save_to_bufferv("png", [], [])[1])


def page(name, w, h, mime="image/jpeg", licence="CC0"):
    return {"title": "File:" + name, "imageinfo": [{
        "url": BASE + "/full/" + urllib.parse.quote(name) + "?utm=1", "width": w, "height": h, "size": 5000, "mime": mime,
        "thumburl": BASE + "/thumb/330px-" + urllib.parse.quote(name) + "?utm=1", "descriptionurl": "page:" + name,
        "extmetadata": {"Artist": {"value": "<a href='x'>Ana &amp; Co</a>"}, "LicenseShortName": {"value": licence}}}]}


def wall(ident, w, h, purity="sfw", path=None):
    return {"id": ident, "url": "https://example.org/w/" + ident, "purity": purity, "dimension_x": w, "dimension_y": h,
            "file_size": 5000, "file_type": "image/jpeg", "path": path or BASE + "/full/%s.jpg" % ident,
            "thumbs": {"large": BASE + "/thumb/%s.jpg" % ident}}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append((self.path, self.headers["User-Agent"]))
        if self.path.startswith("/api") and answer[0] is not None:
            data = answer[0]
        elif "slow" in self.path:
            self.send_response(200)
            self.end_headers()
            try:
                for _i in range(100):
                    self.wfile.write(b"x")
                    time.sleep(0.1)
            except OSError:
                pass
            return
        elif "away" in self.path:
            self.send_response(302)
            self.send_header("Location", "ftp://127.0.0.1/x")
            self.end_headers()
            return
        elif self.path.startswith("/wall?"):
            here = int(urllib.parse.parse_qs(self.path.partition("?")[2]).get("page", ["1"])[0])
            data = json.dumps({"meta": {"current_page": here, "last_page": 2}, "data": [
                wall("abc123", 3840, 2160), wall("tall00", 2000, 3000), wall("adult0", 3840, 2160, purity="nsfw"),
                wall("local0", 3840, 2160, path="file:///etc/hostname"), {"id": "bare00"}]}).encode()
        elif self.path.startswith("/api"):
            data = json.dumps({"continue": {"gcmcontinue": "next"}, "query": {"pages": [
                page("Un lago/../azul.jpg", 5000, 3000), page("tall.jpg", 2000, 3000), page("small.jpg", 800, 500),
                page("movie.webm", 4000, 2000, "video/webm"), {"title": "File:gone.jpg"}]}}).encode()
        else:
            data = b"<html>no" if "bad" in self.path else png(4, 20000) if "bomb" in self.path else png(60, 40)
        self.send_response(status[0])
        self.send_header("Content-Length", str(len(data) * (2 if "short" in self.path else 1)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
BASE = "http://127.0.0.1:%d" % server.server_port
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["LUMEN_GALLERY"] = BASE + "/api"
os.environ["LUMEN_WALLHAVEN"] = BASE + "/wall"
import lumen_gallery as gallery


class Case(unittest.TestCase):
    def setUp(self):
        asked.clear()
        status[0], answer[0] = 200, None

    def one(self, name, **more):
        return gallery.parse({"query": {"pages": [page(name, 3000, 2000, **more)]}})[0][0]

    def test_an_odd_answer_is_not_kept(self):
        for odd in (b"[]", b"{}", b"no", b'{"query": {}}', b'{"error": {"info": "x"}}'):
            answer[0] = odd
            with self.assertRaises(OSError, msg=odd):
                gallery.look("ships")
        answer[0] = json.dumps({"query": {"pages": [{"title": 3, "imageinfo": [{"width": None}]}, 7,
                                                    page("good.jpg", 3000, 2000)]}}).encode()
        self.assertEqual([p.name for p in gallery.look("ships")[0]], ["good"])

    def test_without_a_licence_or_from_a_file_it_is_not_offered(self):
        odd = page("local.jpg", 3000, 2000)
        odd["imageinfo"][0]["url"] = "file:///etc/hostname"
        self.assertEqual(gallery.parse({"query": {"pages": [odd, page("none.jpg", 3000, 2000, licence="")]}})[0], [])
        with self.assertRaises(OSError):
            gallery._get("file:///etc/hostname")
        with self.assertRaises(OSError):
            gallery._get(BASE + "/away")

    def test_a_small_picture_cut_short_or_huge_is_not_kept(self):
        for name in ("short.jpg", "bomb.jpg", "bad.jpg"):
            p = self.one(name)
            with self.assertRaises(OSError, msg=name):
                gallery.thumbnail(p, 216, 122)
            self.assertIsNone(gallery._kept(p.small, ".img")[1])
        pix = gallery.thumbnail(self.one("fine.jpg"), 216, 122)
        self.assertEqual((pix.get_width(), pix.get_height()), (216, 122))

    def test_a_slow_one_ends(self):
        start = time.monotonic()
        with unittest.mock.patch.object(gallery, "SLOW", (0.5, 1000)), self.assertRaises(TimeoutError):
            gallery._get(BASE + "/slow")
        self.assertIsNone(gallery._get(BASE + "/slow", stop=lambda: time.monotonic() - start > 1))
        self.assertLess(time.monotonic() - start, 5)

    def test_many_at_once_all_keep_who_made_them(self):
        found, many = [], [self.one("many%d.jpg" % i) for i in range(12)]
        threads = [threading.Thread(target=lambda p=p: found.append(gallery.take(p, 1920))) for p in many]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        self.assertEqual(len(set(found)), 12)
        self.assertEqual({gallery.credits()[os.path.basename(p)]["author"] for p in found}, {"Ana & Co"})
        self.assertFalse([n for n in os.listdir(gallery.lumen_wallpapers.KEPT) if n.endswith(".part")])

    def test_one_of_the_users_with_that_name(self):
        p, theirs = self.one("own.jpg"), gallery.lumen_wallpapers.KEPT + "/own.jpg"
        os.makedirs(os.path.dirname(theirs), exist_ok=True)
        open(theirs, "w").close()
        self.assertIsNone(gallery.taken(p))
        path = gallery.take(p, 1920)
        self.assertEqual((os.path.basename(path), gallery.taken(p)), ("own-2.jpg", path))
        self.assertEqual(gallery.take(p, 1920), path, "it is not taken twice")
        self.assertEqual(os.path.getsize(theirs), 0)
        gallery.forget(path)
        self.assertIsNone(gallery.taken(p))

    def test_credits_written_by_hand(self):
        with unittest.mock.patch.object(gallery, "CREDITS", HOME + "/odd.json"):
            with open(gallery.CREDITS, "w") as f:
                json.dump({"a": "x", "b": {"author": ["Ana"], "licence": "CC0"}}, f)
            self.assertEqual(gallery.credits(), {"b": {"licence": "CC0"}})

    def test_who_made_it_without_its_marks(self):
        self.assertEqual(gallery._plain("<style>.a{color:red}</style><span title='a>b'>Bob</span>"), "Bob")

    def test_it_does_not_work_now(self):
        status[0] = 500
        with self.assertRaises(urllib.error.HTTPError):
            gallery.look("fractals")

    def test_only_what_can_be_a_wallpaper(self):
        found, start = gallery.look("lakes")
        self.assertEqual([p.name for p in found], ["Un lago/../azul"])
        self.assertEqual((start, found[0].author, found[0].licence), ("next", "Ana & Co", "CC0"))
        self.assertNotIn("?", found[0].full)
        self.assertIn("lumen", gallery.CACHE)
        self.assertNotIn(os.path.basename(os.path.expanduser("~")), asked[0][1] if asked else "")
        before = len(asked)
        gallery.look("lakes")
        self.assertEqual(len(asked), before, "it is not asked for twice")

    def test_taking_one(self):
        p = gallery.look("lakes")[0][0]
        self.assertIsNone(gallery.taken(p))
        parts = []
        path = gallery.take(p, 1920, parts.append)
        self.assertEqual(os.path.dirname(path), gallery.lumen_wallpapers.KEPT, "its name leads nowhere else")
        self.assertEqual((gallery.taken(p), parts[-1]), (path, 1))
        self.assertIn("/thumb/3840px-", asked[-1][0], "the size that is enough")
        self.assertEqual(gallery.credits()[os.path.basename(path)]["author"], "Ana & Co")
        gallery.forget(path)
        self.assertNotEqual(gallery.take(p, 6000), path)
        self.assertIn("/full/", asked[-1][0])

    def test_what_is_not_a_picture_is_not_kept(self):
        p = gallery.parse({"query": {"pages": [page("bad.jpg", 3000, 2000)]}})[0][0]
        with self.assertRaises(OSError):
            gallery.take(p, 1920)
        self.assertFalse([n for n in os.listdir(gallery.lumen_wallpapers.KEPT) if "bad" in n])

    def test_it_can_ask_to_wait(self):
        status[0] = 429
        with self.assertRaises(gallery.Busy):
            gallery.look("cars")
        status[0] = 200
        self.assertTrue(gallery.look("cars")[0], "and nothing of that is kept")

    def what(self):
        return dict(urllib.parse.parse_qsl(asked[-1][0].partition("?")[2]))

    def test_anime_only_what_is_for_everyone(self):
        found, start = gallery.look("anime")
        self.assertEqual([p.name for p in found], ["wallhaven-abc123"])
        self.assertEqual((found[0].licence, found[0].author, found[0].page), ("", "", "https://example.org/w/abc123"))
        q = self.what()
        self.assertEqual((q["categories"], q["purity"], q["atleast"]), ("010", "100", "1920x1080"))
        self.assertEqual(start, 2)
        self.assertIsNone(gallery.look("anime", start)[1], "that was the last")
        self.assertEqual(self.what()["page"], "2")

    def test_searching_and_by_colour(self):
        gallery.look("lakes", words="  red fox ")
        q = self.what()
        self.assertTrue(asked[-1][0].startswith("/wall?"))
        self.assertEqual((q["q"], q["categories"], q["sorting"], q["purity"]), ("red fox", "110", "relevance", "100"))
        gallery.look("anime", colour="0066cc")
        q = self.what()
        self.assertEqual((q["colors"], q["categories"], q["sorting"]), ("0066cc", "010", "toplist"))
        self.assertNotIn("q", q)
        before = len(asked)
        gallery.look("galaxies", words="   ")
        self.assertTrue(asked[before][0].startswith("/api?"), "blank words are no search")

    def test_one_of_no_known_licence_is_taken(self):
        p = gallery.look("anime")[0][0]
        path = gallery.take(p, 1920)
        self.assertEqual(os.path.basename(path), "wallhaven-abc123.jpg")
        self.assertEqual(gallery.credits()[os.path.basename(path)]["page"], p.page)
        self.assertEqual(gallery.taken(p), path)
        gallery.forget(path)
        os.remove(path)

    def test_stopping(self):
        p = gallery.parse({"query": {"pages": [page("late.jpg", 3000, 2000)]}})[0][0]
        self.assertIsNone(gallery.take(p, 1920, stop=lambda: True))
        self.assertFalse([n for n in os.listdir(gallery.lumen_wallpapers.KEPT) if "late" in n])
        looked = []
        with unittest.mock.patch.object(gallery, "_good", looked.append):       # closed while it is looked at
            self.assertIsNone(gallery.take(p, 1920, stop=lambda: bool(looked)))
        self.assertTrue(looked)
        self.assertFalse([n for n in os.listdir(gallery.lumen_wallpapers.KEPT) if "late" in n])


if __name__ == "__main__":
    unittest.main()
