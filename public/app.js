const state = {
  panels: [],
  activePanelId: null,
  selectedLinkId: null,
  renameCategoryId: null,
};

const panelTabsEl = document.getElementById('panelTabs');
const panelContentEl = document.getElementById('panelContent');
const clockEl = document.getElementById('clock');
const dbCountsEl = document.getElementById('dbCounts');
const renameDialog = document.getElementById('renameDialog');
const renameForm = document.getElementById('renameForm');
const renameInput = document.getElementById('renameInput');
const newsCategoryDialog = document.getElementById('newsCategoryDialog');
const newsCategoryForm = document.getElementById('newsCategoryForm');
const newsCategoryInput = document.getElementById('newsCategoryInput');

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function tickClock() {
  const now = new Date();
  clockEl.textContent = now.toLocaleString(undefined, {
    month: 'short',
    day: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function getActivePanel() {
  return state.panels.find((panel) => panel.id === state.activePanelId) || state.panels[0];
}

function renderTabs() {
  panelTabsEl.innerHTML = '';
  state.panels.forEach((panel) => {
    const btn = document.createElement('button');
    btn.className = `panel-tab ${panel.id === state.activePanelId ? 'active' : ''}`;
    btn.textContent = panel.name;
    btn.draggable = true;
    btn.dataset.id = panel.id;
    btn.addEventListener('click', () => {
      state.activePanelId = panel.id;
      state.selectedLinkId = null;
      render();
    });
    btn.addEventListener('dragstart', (e) => e.dataTransfer.setData('text/plain', String(panel.id)));
    btn.addEventListener('dragover', (e) => e.preventDefault());
    btn.addEventListener('drop', async (e) => {
      e.preventDefault();
      const draggedId = Number(e.dataTransfer.getData('text/plain'));
      if (!draggedId || draggedId === panel.id) return;
      const ordered = [...state.panels];
      const sourceIdx = ordered.findIndex((p) => p.id === draggedId);
      const targetIdx = ordered.findIndex((p) => p.id === panel.id);
      const [moved] = ordered.splice(sourceIdx, 1);
      ordered.splice(targetIdx, 0, moved);
      state.panels = ordered;
      await api('/api/panels/reorder', { method: 'POST', body: { panelIds: ordered.map((p) => p.id) } });
      renderTabs();
    });
    panelTabsEl.appendChild(btn);
  });
}

function startInlineCategoryRename(titleEl, category) {
  const input = document.createElement('input');
  input.className = 'inline-editor';
  input.value = category.name;
  titleEl.replaceWith(input);
  input.focus();
  input.select();

  const save = async () => {
    const value = input.value.trim();
    if (!value || value === category.name) return render();
    await api(`/api/categories/${category.id}`, { method: 'PATCH', body: { name: value } });
    await refresh();
  };

  input.addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      await save();
    }
    if (e.key === 'Escape') render();
  });
  input.addEventListener('blur', save);
}

function renderPanel() {
  const panel = getActivePanel();
  if (!panel) {
    panelContentEl.innerHTML = '<p>No panels found.</p>';
    return;
  }

  panelContentEl.className = panel.name === 'Learning' ? 'panel-learning' : '';
  panelContentEl.innerHTML = '';

  const header = document.createElement('div');
  header.className = 'panel-header';
  const addCategoryButton = document.createElement('button');
  addCategoryButton.textContent = '+ Category';
  addCategoryButton.addEventListener('click', async () => {
    if (panel.name === 'News') {
      newsCategoryInput.value = '';
      newsCategoryDialog.showModal();
      return;
    }
    const categoryName = prompt(`New category for ${panel.name}`);
    if (!categoryName) return;
    await api('/api/categories', { method: 'POST', body: { panelId: panel.id, name: categoryName.trim() } });
    await refresh();
  });
  header.appendChild(addCategoryButton);
  panelContentEl.appendChild(header);

  panel.categories.forEach((category) => {
    const categoryEl = document.createElement('section');
    categoryEl.className = 'category';

    const head = document.createElement('div');
    head.className = 'category-head';

    const title = document.createElement('h3');
    title.className = 'category-title';
    title.textContent = category.name;
    title.title = 'Click to rename inline';
    title.addEventListener('click', () => startInlineCategoryRename(title, category));

    const actions = document.createElement('div');
    actions.className = 'category-actions';
    const modalRenameButton = document.createElement('button');
    modalRenameButton.textContent = 'Rename';
    modalRenameButton.addEventListener('click', () => {
      state.renameCategoryId = category.id;
      renameInput.value = category.name;
      renameDialog.showModal();
    });
    actions.appendChild(modalRenameButton);

    head.append(title, actions);
    categoryEl.appendChild(head);

    const list = document.createElement('ul');
    list.className = 'link-list';

    category.links.forEach((link) => {
      const li = document.createElement('li');
      li.className = `link-item ${state.selectedLinkId === link.id ? 'selected' : ''}`;
      li.addEventListener('click', () => {
        state.selectedLinkId = link.id;
        renderPanel();
      });

      const main = document.createElement('div');
      main.className = 'link-main';
      main.innerHTML = `<a href="${link.url}" target="_blank" rel="noreferrer">${link.name}</a><p>${link.description || ''}</p>`;

      const controls = document.createElement('div');
      controls.className = 'link-controls';
      const edit = document.createElement('button');
      edit.textContent = 'Edit';
      edit.addEventListener('click', async (e) => {
        e.stopPropagation();
        const name = prompt('Link name', link.name);
        if (!name) return;
        const description = prompt('Description', link.description || '') || '';
        const url = prompt('URL', link.url);
        if (!url) return;
        await api(`/api/links/${link.id}`, { method: 'PATCH', body: { name, description, url } });
        await refresh();
      });

      const del = document.createElement('button');
      del.textContent = 'Delete';
      del.addEventListener('click', async (e) => {
        e.stopPropagation();
        await api(`/api/links/${link.id}`, { method: 'DELETE' });
        state.selectedLinkId = null;
        await refresh();
      });
      controls.append(edit, del);

      li.append(main, controls);
      list.appendChild(li);
    });

    categoryEl.appendChild(list);
    panelContentEl.appendChild(categoryEl);
  });

  const form = document.createElement('form');
  form.className = 'add-link-form';
  form.innerHTML = `
    <input name="name" placeholder="Name" required />
    <select name="categoryId" required>
      <option value="">Category</option>
      ${panel.categories.map((c) => `<option value="${c.id}">${c.name}</option>`).join('')}
    </select>
    <input class="full" name="description" placeholder="Description" />
    <input class="full" name="url" placeholder="https://..." required type="url" />
    <button type="submit">Add Link</button>
  `;
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    await api('/api/links', {
      method: 'POST',
      body: {
        name: data.get('name'),
        description: data.get('description'),
        url: data.get('url'),
        categoryId: Number(data.get('categoryId')),
      },
    });
    form.reset();
    await refresh();
  });

  panelContentEl.appendChild(form);
}

function render() {
  renderTabs();
  renderPanel();
}

async function refresh() {
  state.panels = await api('/api/dashboard');
  if (!state.activePanelId && state.panels[0]) state.activePanelId = state.panels[0].id;
  if (!state.panels.some((p) => p.id === state.activePanelId)) state.activePanelId = state.panels[0]?.id;
  render();

  const counts = await api('/api/stats');
  dbCountsEl.textContent = `SQLite → Panels: ${counts.panels} | Categories: ${counts.categories} | Links: ${counts.links}`;
}

renameForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const value = renameInput.value.trim();
  if (!value || !state.renameCategoryId) return;
  await api(`/api/categories/${state.renameCategoryId}`, { method: 'PATCH', body: { name: value } });
  state.renameCategoryId = null;
  renameDialog.close();
  await refresh();
});

newsCategoryForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const panel = getActivePanel();
  if (!panel || panel.name !== 'News') return;
  const value = newsCategoryInput.value.trim();
  if (!value) return;
  await api('/api/categories', { method: 'POST', body: { panelId: panel.id, name: value } });
  newsCategoryDialog.close();
  await refresh();
});

tickClock();
setInterval(tickClock, 1000);
refresh();
