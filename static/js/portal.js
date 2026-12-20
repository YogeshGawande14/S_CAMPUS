const menu = document.querySelector('.menu-toggle');
const drawer = document.querySelector('#report-drawer');
const drawerContent = drawer.querySelector('.drawer-content');
let drawerChanged = false;

function setNavigation(open) {
  document.body.classList.toggle('nav-open', open);
  menu.setAttribute('aria-expanded', String(open));
  menu.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
}

menu.addEventListener('click', () => setNavigation(!document.body.classList.contains('nav-open')));
document.querySelector('[data-close-nav]').addEventListener('click', () => setNavigation(false));
document.querySelectorAll('.side-link').forEach((link) => link.addEventListener('click', () => setNavigation(false)));
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') setNavigation(false);
});
window.matchMedia('(min-width: 901px)').addEventListener('change', (event) => {
  if (event.matches) setNavigation(false);
});

function toast(message) {
  const box = document.createElement('div');
  box.className = 'notice toast';
  box.setAttribute('role', 'status');
  const text = document.createElement('span');
  text.textContent = message;
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'icon-button';
  close.setAttribute('aria-label', 'Dismiss notification');
  close.textContent = '×';
  close.addEventListener('click', () => box.remove());
  box.append(text, close);
  document.body.append(box);
  window.setTimeout(() => box.remove(), 5000);
}

document.querySelectorAll('[data-toast]').forEach((notice) => {
  toast(notice.textContent.trim());
  notice.remove();
});

function updateSla() {
  document.querySelectorAll('[data-deadline]').forEach((badge) => {
    const hours = (Number(badge.dataset.deadline) * 1000 - Date.now()) / 3600000;
    const late = hours < 0;
    badge.textContent = late ? 'Overdue by ' + Math.max(1, Math.ceil(-hours)) + 'h' : Math.max(1, Math.ceil(hours)) + 'h left';
    badge.classList.toggle('sla-late', late);
  });
}

async function renderDrawer(response) {
  if (!response.ok) throw new Error('Unable to load report');
  const page = new DOMParser().parseFromString(await response.text(), 'text/html');
  const detail = page.querySelector('#report-detail');
  if (!detail) throw new Error('Report details are unavailable');
  const notice = page.querySelector('[data-toast]');
  drawerContent.replaceChildren(document.importNode(detail, true));
  if (notice) toast(notice.textContent.trim());
  updateSla();
}

document.addEventListener('click', async (event) => {
  const link = event.target.closest('a[data-drawer]');
  if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || !drawer.showModal) return;
  event.preventDefault();
  drawerContent.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>';
  drawerContent.setAttribute('aria-busy', 'true');
  drawerChanged = false;
  drawer.showModal();
  try {
    await renderDrawer(await fetch(link.href));
  } catch (error) {
    drawer.close();
    window.location.assign(link.href);
  } finally {
    drawerContent.removeAttribute('aria-busy');
  }
});

drawer.querySelector('[data-close-drawer]').addEventListener('click', () => drawer.close());
drawer.addEventListener('click', (event) => {
  if (event.target === drawer) drawer.close();
});
drawer.addEventListener('close', () => {
  if (drawerChanged) window.location.reload();
});

drawer.addEventListener('submit', async (event) => {
  const form = event.target;
  if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
    event.preventDefault();
    return;
  }
  event.preventDefault();
  const submit = form.querySelector('button');
  if (submit) submit.disabled = true;
  try {
    const response = await fetch(form.action, { method: 'POST', body: new FormData(form) });
    await renderDrawer(response);
    drawerChanged = true;
    drawer.scrollTop = 0;
  } catch (error) {
    toast('The update could not be confirmed. Refresh the report before trying again.');
  } finally {
    if (submit) submit.disabled = false;
  }
});

document.querySelectorAll('form[data-confirm]').forEach((form) => {
  if (!drawer.contains(form)) form.addEventListener('submit', (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

updateSla();
window.setInterval(updateSla, 60000);

const locationInput = document.querySelector('[data-similar-url]');
const similarPanel = document.querySelector('#similar-reports');
if (locationInput && similarPanel) {
  let searchTimer;
  let searchVersion = 0;
  locationInput.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    const location = locationInput.value.trim();
    const version = ++searchVersion;
    similarPanel.hidden = true;
    similarPanel.replaceChildren();
    if (location.length < 3) return;
    searchTimer = window.setTimeout(async () => {
      try {
        const url = new URL(locationInput.dataset.similarUrl, window.location.origin);
        url.searchParams.set('location', location);
        const response = await fetch(url);
        if (!response.ok) return;
        const rows = await response.json();
        if (version !== searchVersion || !rows.length) return;
        const heading = document.createElement('p');
        heading.textContent = 'Open reports at this location';
        const list = document.createElement('ul');
        rows.forEach((row) => {
          const item = document.createElement('li');
          const link = document.createElement('a');
          const student = locationInput.dataset.studentId;
          link.href = student ? '/student/reports/' + row.id + '?student_id=' + encodeURIComponent(student) : '/reports/' + row.id;
          link.textContent = row.title + ' · ' + row.status;
          item.append(link);
          list.append(item);
        });
        similarPanel.append(heading, list);
        similarPanel.hidden = false;
      } catch (error) {
        similarPanel.hidden = true;
      }
    }, 350);
  });
}
