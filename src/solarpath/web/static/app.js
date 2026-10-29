/* Progressive enhancement: all review actions continue to use validated server forms. */
(() => {
  'use strict';
  document.querySelectorAll('[data-enhanced]').forEach(el => { el.hidden = false; });
  const search = document.querySelector('#value-search');
  const filter = document.querySelector('#value-status');
  const rows = [...document.querySelectorAll('[data-value-row]')];
  function filterValues() {
    const query = search.value.trim().toLocaleLowerCase();
    let visible = 0;
    rows.forEach(row => {
      const pending = ['Unreviewed', 'Stale'].includes(row.dataset.review);
      const matches = filter.value === 'all' || (filter.value === 'pending' && pending) ||
        (filter.value === 'required' && row.dataset.required === '1') ||
        (filter.value === 'issues' && row.dataset.issue === '1');
      // Search evidence cells, not hidden decision controls or their option labels.
      const content = [...row.cells].filter(cell => !cell.querySelector('details')).map(cell => cell.textContent).join(' ');
      row.hidden = !(matches && content.toLocaleLowerCase().includes(query));
      if (!row.hidden) visible++;
      if (row.hidden) row.querySelectorAll('input[name="ids"]').forEach(box => { box.checked = false; });
    });
    document.querySelectorAll('[data-value-group]').forEach(group => {
      group.hidden = ![...group.querySelectorAll('[data-value-row]')].some(row => !row.hidden);
    });
    document.querySelector('#value-count').textContent = `${visible} of ${rows.length} values`;
    document.querySelector('#value-empty').hidden = visible !== 0;
    updateSelections();
  }
  function updateSelections() {
    document.querySelectorAll('[data-selection]').forEach(counter => {
      const id = counter.dataset.selection;
      const selected = document.querySelectorAll(`input[form="${id}"][name="ids"]:checked`).length;
      counter.textContent = `${selected} selected`;
      document.querySelector(`button[form="${id}"]`).disabled = !selected;
    });
  }
  if (search && filter) {
    search.addEventListener('input', filterValues);
    filter.addEventListener('change', filterValues);
    filterValues();
  }
  document.querySelectorAll('input[name="ids"]').forEach(box => box.addEventListener('change', updateSelections));
  const file = document.querySelector('#up-file');
  if (file) file.addEventListener('change', () => {
    const selected = file.files[0];
    const message = selected && selected.size > Number(file.dataset.maxBytes) ? 'This file is too large. Choose a smaller PDF.' :
      selected && !selected.name.toLowerCase().endsWith('.pdf') ? 'Choose a PDF file.' : '';
    file.setCustomValidity(message);
    document.querySelector('#upload-feedback').textContent = message || (selected ?
      `${selected.name} · ${(selected.size / 1048576).toFixed(2)} MiB · ready to upload` : 'Choose a PDF. It will be validated before extraction.');
    if (message) file.reportValidity();
  });
  // Retain location through post/redirect/get without storing evidence or credentials.
  const sectionKey = `solarpath-section:${location.pathname}`;
  document.querySelectorAll('form[method="post"]').forEach(form => {
    form.addEventListener('submit', event => {
      if (form.dataset.submitting) { event.preventDefault(); return; }
      const bulkId = form.id.startsWith('bulk-') ? form.id : null;
      if (bulkId && !document.querySelector(`input[form="${bulkId}"][name="ids"]:checked`)) {
        event.preventDefault(); return;
      }
      const section = form.closest('section')?.querySelector('h2[id]');
      try { if (section) sessionStorage.setItem(sectionKey, section.id); } catch (_) { /* Storage is optional. */ }
      form.dataset.submitting = 'true';
      form.setAttribute('aria-busy', 'true');
      if (event.submitter) {
        event.submitter.dataset.originalText = event.submitter.textContent;
        event.submitter.textContent = 'Saving…';
        // Keep form fields enabled so the browser includes them in the request.
        event.submitter.setAttribute('aria-disabled', 'true');
      }
    });
  });
  try {
    const section = sessionStorage.getItem(sectionKey);
    sessionStorage.removeItem(sectionKey);
    if (section && new URLSearchParams(location.search).has('msg') && !location.hash && document.getElementById(section)) {
      location.hash = section;
    }
  } catch (_) { /* Navigation works without session storage. */ }
  const links = [...document.querySelectorAll('.tabs a')];
  function highlight(id) {
    links.forEach(link => {
      if (link.hash === `#${id}`) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  if ('IntersectionObserver' in window && links.length) {
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => { if (entry.isIntersecting) highlight(entry.target.id); });
    }, {rootMargin: '-10% 0px -70% 0px'});
    links.forEach(link => { const heading = document.querySelector(link.hash); if (heading) observer.observe(heading); });
    highlight(location.hash.slice(1) || 'h-ready');
  }
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[data-submitting]').forEach(form => {
      delete form.dataset.submitting; form.removeAttribute('aria-busy');
    });
    document.querySelectorAll('[data-original-text]').forEach(button => {
      button.textContent = button.dataset.originalText; button.removeAttribute('aria-disabled');
    });
    updateSelections();
  });
})();
