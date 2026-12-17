const status = document.querySelector('#dashboard-status');
let refreshInProgress = null;
let controlInProgress = false;

function showDashboard(html) {
  const page = new DOMParser().parseFromString(html, 'text/html');
  const data = page.querySelector('#dashboard-data');
  const mode = page.querySelector('.demo-bar');
  const controls = page.querySelector('.presentation-controls');
  if (!data || !mode || !controls) throw new Error('Invalid dashboard response');
  const detailsOpen = document.querySelector('#dashboard-details')?.open;
  data.querySelector('#dashboard-details').open = !!detailsOpen;
  document.querySelector('#dashboard-data').replaceChildren(...data.childNodes);
  const currentMode = document.querySelector('.demo-bar');
  const currentControls = document.querySelector('.presentation-controls');
  if (currentMode.outerHTML !== mode.outerHTML) currentMode.replaceWith(mode);
  if (currentControls.outerHTML !== controls.outerHTML) currentControls.replaceWith(controls);
  status.textContent = 'Live updates on';
}

function refreshDashboard() {
  if (refreshInProgress) return refreshInProgress;
  refreshInProgress = (async () => {
    try {
      const response = await fetch('/dashboard', { cache: 'no-store' });
      if (!response.ok) throw new Error('Dashboard unavailable');
      showDashboard(await response.text());
    } catch (error) {
      status.textContent = 'Live updates unavailable. Retrying…';
    }
  })().finally(() => { refreshInProgress = null; });
  return refreshInProgress;
}

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || !form.matches('.controls form, .demo-bar form') || event.defaultPrevented) return;
  event.preventDefault();
  if (controlInProgress || !event.submitter) return;
  controlInProgress = true;
  const submitter = event.submitter;
  const data = new FormData(form);
  data.append(submitter.name, submitter.value);
  submitter.disabled = true;
  try {
    if (refreshInProgress) await refreshInProgress;
    const response = await fetch(form.action, { method: 'POST', body: data, cache: 'no-store' });
    if (!response.ok) throw new Error('Control failed');
    await refreshDashboard();
  } catch (error) {
    status.textContent = 'Control failed. Please try again.';
  } finally {
    controlInProgress = false;
    submitter.disabled = false;
  }
});

setInterval(() => {
  if (!document.hidden && !controlInProgress) refreshDashboard();
}, 2000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !controlInProgress) refreshDashboard();
});
