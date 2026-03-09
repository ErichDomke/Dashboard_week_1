# OPS Dashboard (Localhost New Tab)

Run locally:

```bash
python app.py
```

Open `http://localhost:3000`.

To use as a browser new tab page, point your browser's new-tab override extension/tool to `http://localhost:3000`.

## Features
- Panels: Work, Learning, News
- Drag-and-drop panel reordering
- Independent categories per panel
- Category rename via modal and inline click-to-edit
- Add Link form: name, description, URL, category dropdown
- News panel has Add Category dialog
- Learning panel uses dark mode styling
- Selected link shows edit/delete controls
- Live clock + SQLite counts (panels/categories/links)

Data persists in `dashboard.db` (SQLite).
