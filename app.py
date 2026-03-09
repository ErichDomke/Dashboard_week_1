import json
import os
import sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = os.path.dirname(__file__)
DB_PATH = os.path.join(ROOT, "dashboard.db")
PUBLIC_DIR = os.path.join(ROOT, "public")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS panels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            position INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            panel_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            position INTEGER NOT NULL,
            FOREIGN KEY(panel_id) REFERENCES panels(id) ON DELETE CASCADE
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            url TEXT NOT NULL,
            position INTEGER NOT NULL,
            FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE CASCADE
        )
        """
    )

    count = cur.execute("SELECT COUNT(*) AS c FROM panels").fetchone()["c"]
    if count == 0:
        seed = {
            "Work": {
                "Analytics": [("Plausible", "Website analytics", "https://plausible.io")],
                "Hosting": [("Vercel", "Frontend deployments", "https://vercel.com")],
            },
            "Learning": {
                "Read Later": [("MDN Docs", "JavaScript reference", "https://developer.mozilla.org")]
            },
            "News": {
                "Daily Briefing": [("Hacker News", "Tech headlines", "https://news.ycombinator.com")]
            },
        }
        for p_idx, (panel_name, categories) in enumerate(seed.items()):
            cur.execute("INSERT INTO panels(name, position) VALUES(?, ?)", (panel_name, p_idx))
            panel_id = cur.lastrowid
            for c_idx, (cat_name, links) in enumerate(categories.items()):
                cur.execute(
                    "INSERT INTO categories(panel_id, name, position) VALUES (?, ?, ?)",
                    (panel_id, cat_name, c_idx),
                )
                cat_id = cur.lastrowid
                for l_idx, (name, desc, url) in enumerate(links):
                    cur.execute(
                        "INSERT INTO links(category_id, name, description, url, position) VALUES (?, ?, ?, ?, ?)",
                        (cat_id, name, desc, url, l_idx),
                    )

    conn.commit()
    conn.close()


def read_dashboard(conn):
    panels = conn.execute("SELECT * FROM panels ORDER BY position, id").fetchall()
    categories = conn.execute("SELECT * FROM categories ORDER BY position, id").fetchall()
    links = conn.execute("SELECT * FROM links ORDER BY position, id").fetchall()

    result = []
    for panel in panels:
        panel_categories = []
        for cat in [c for c in categories if c["panel_id"] == panel["id"]]:
            panel_categories.append(
                {
                    **dict(cat),
                    "links": [dict(l) for l in links if l["category_id"] == cat["id"]],
                }
            )
        result.append({**dict(panel), "categories": panel_categories})
    return result


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, payload, status=200, content_type="text/plain"):
        body = payload.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, rel):
        if rel == "/":
            rel = "/index.html"
        path = os.path.normpath(os.path.join(PUBLIC_DIR, rel.lstrip("/")))
        if not path.startswith(PUBLIC_DIR) or not os.path.exists(path) or os.path.isdir(path):
            return False
        ctype = "text/plain"
        if path.endswith(".html"):
            ctype = "text/html"
        elif path.endswith(".css"):
            ctype = "text/css"
        elif path.endswith(".js"):
            ctype = "application/javascript"
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        conn = get_db()
        try:
            if parsed.path == "/api/dashboard":
                self._send_json(read_dashboard(conn))
                return
            if parsed.path == "/api/stats":
                stats = {
                    "panels": conn.execute("SELECT COUNT(*) c FROM panels").fetchone()["c"],
                    "categories": conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"],
                    "links": conn.execute("SELECT COUNT(*) c FROM links").fetchone()["c"],
                    "updated_at": datetime.utcnow().isoformat() + "Z",
                }
                self._send_json(stats)
                return
        finally:
            conn.close()

        if self._serve_static(parsed.path):
            return
        with open(os.path.join(PUBLIC_DIR, "index.html"), "r", encoding="utf-8") as f:
            self._send_text(f.read(), content_type="text/html")

    def do_POST(self):
        parsed = urlparse(self.path)
        payload = self._read_json()
        conn = get_db()
        cur = conn.cursor()
        try:
            if parsed.path == "/api/panels/reorder":
                panel_ids = payload.get("panelIds", [])
                for idx, panel_id in enumerate(panel_ids):
                    cur.execute("UPDATE panels SET position=? WHERE id=?", (idx, panel_id))
                conn.commit()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/categories":
                panel_id = payload.get("panelId")
                name = (payload.get("name") or "").strip()
                if not panel_id or not name:
                    self._send_json({"error": "panelId and name required"}, 400)
                    return
                max_pos = cur.execute(
                    "SELECT COALESCE(MAX(position),-1) AS max_pos FROM categories WHERE panel_id=?", (panel_id,)
                ).fetchone()["max_pos"]
                cur.execute(
                    "INSERT INTO categories(panel_id,name,position) VALUES(?,?,?)",
                    (panel_id, name, max_pos + 1),
                )
                conn.commit()
                self._send_json({"id": cur.lastrowid})
                return
            if parsed.path == "/api/links":
                category_id = payload.get("categoryId")
                name = (payload.get("name") or "").strip()
                url = (payload.get("url") or "").strip()
                description = (payload.get("description") or "").strip()
                if not category_id or not name or not url:
                    self._send_json({"error": "categoryId, name, url required"}, 400)
                    return
                max_pos = cur.execute(
                    "SELECT COALESCE(MAX(position),-1) AS max_pos FROM links WHERE category_id=?", (category_id,)
                ).fetchone()["max_pos"]
                cur.execute(
                    "INSERT INTO links(category_id,name,description,url,position) VALUES(?,?,?,?,?)",
                    (category_id, name, description, url, max_pos + 1),
                )
                conn.commit()
                self._send_json({"id": cur.lastrowid})
                return
            self._send_json({"error": "Not found"}, 404)
        finally:
            conn.close()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        payload = self._read_json()
        conn = get_db()
        cur = conn.cursor()
        try:
            if parsed.path.startswith("/api/categories/"):
                category_id = parsed.path.split("/")[-1]
                name = (payload.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "name required"}, 400)
                    return
                cur.execute("UPDATE categories SET name=? WHERE id=?", (name, category_id))
                conn.commit()
                self._send_json({"ok": True})
                return
            if parsed.path.startswith("/api/links/"):
                link_id = parsed.path.split("/")[-1]
                name = (payload.get("name") or "").strip()
                url = (payload.get("url") or "").strip()
                if not name or not url:
                    self._send_json({"error": "name and url required"}, 400)
                    return
                description = (payload.get("description") or "").strip()
                cur.execute("UPDATE links SET name=?, description=?, url=? WHERE id=?", (name, description, url, link_id))
                conn.commit()
                self._send_json({"ok": True})
                return
            self._send_json({"error": "Not found"}, 404)
        finally:
            conn.close()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        conn = get_db()
        cur = conn.cursor()
        try:
            if parsed.path.startswith("/api/links/"):
                link_id = parsed.path.split("/")[-1]
                cur.execute("DELETE FROM links WHERE id=?", (link_id,))
                conn.commit()
                self._send_json({"ok": True})
                return
            self._send_json({"error": "Not found"}, 404)
        finally:
            conn.close()


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", 3000), Handler)
    print("Dashboard running at http://localhost:3000")
    server.serve_forever()
