const form = document.querySelector('#booking-form');
const message = document.querySelector('#booking-message');
let pending = false;

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (pending || !event.submitter) return;
  const submitter = event.submitter;
  const data = new FormData(form);
  data.append(submitter.name, submitter.value);
  pending = true;
  submitter.disabled = true;
  message.hidden = true;

  try {
    const response = await fetch(form.action || window.location.href, {
      method: 'POST',
      body: data,
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    });
    const result = await response.json();
    if (result.deposit_required) {
      // Re-submit the exact seats through the normal checkout flow.
      const checkout = document.createElement('form');
      checkout.method = 'POST';
      checkout.action = form.action || window.location.href;
      for (const [name, value] of [['csrf', data.get('csrf')], ...result.seats.map(id => ['seats', id])]) {
        const input = document.createElement('input');
        input.type = 'hidden'; input.name = name; input.value = value;
        checkout.appendChild(input);
      }
      document.body.appendChild(checkout);
      checkout.submit();
      return;
    }
    if (!response.ok || !result.ok) throw new Error(result.error || 'Could not reserve seats.');
    if (result.released) {
      submitter.classList.remove('mine');
      submitter.classList.add('available');
      submitter.name = 'seats';
      submitter.setAttribute('aria-label', `Seat ${submitter.title}, available`);
      return;
    }
    for (const id of result.seats) {
      const seat = form.querySelector(`button[name="seats"][value="${id}"]`);
      if (seat) {
        seat.classList.remove('available');
        seat.classList.add('mine');
        seat.name = 'release';
        seat.disabled = false;
        seat.setAttribute('aria-label', `${seat.title}, reserved by you`);
      }
    }
  } catch (error) {
    message.hidden = false;
    message.textContent = `${error.message} Refresh the page to see the latest availability.`;
  } finally {
    pending = false;
    submitter.disabled = false;
  }
});
