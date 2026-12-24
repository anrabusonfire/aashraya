(() => {
  const start = () => {
    const panel = document.getElementById('website-setup');
    if (!panel) return;
    const running = new Set(['queued', 'discovering', 'verifying']);
    const update = async () => {
      try {
        const response = await fetch(panel.dataset.statusUrl, { credentials: 'same-origin', cache: 'no-store' });
        if (!response.ok) throw new Error('Status unavailable');
        const data = await response.json();
        panel.querySelector('.setup-state').textContent = data.state.replaceAll('_', ' ');
        panel.querySelector('.setup-stage').textContent = data.stage;
        const target = panel.querySelector('.setup-sections');
        target.replaceChildren();
        for (const section of data.report.sections || []) {
          const paragraph = document.createElement('p');
          paragraph.textContent = `${section.label}: ${section.notice_count} notices detected; ${(section.samples || []).length} samples checked.`;
          target.appendChild(paragraph);
        }
        const ingestion = data.report.initial_ingestion;
        if (ingestion) {
          const paragraph = document.createElement('p');
          paragraph.textContent = `Initial ingestion: ${ingestion.state.replaceAll('_', ' ')}. ${ingestion.pending_jobs ?? 0} pending jobs. ${ingestion.documents ?? 0} documents stored.`;
          target.appendChild(paragraph);
        }
        const details = document.getElementById('website-setup-details');
        if (details) details.textContent = JSON.stringify(data.report, null, 2);
        if (running.has(data.state) || (ingestion && ['queued', 'running'].includes(ingestion.state))) window.setTimeout(update, 4000);
        else if (running.has(panel.dataset.state) || ['queued', 'running'].includes(panel.dataset.ingestionState)) {
          const note = document.createElement('p');
          note.textContent = 'Processing finished. Reload this page to refresh the saved controls and website name.';
          target.appendChild(note);
        }
        panel.dataset.state = data.state;
        panel.dataset.ingestionState = ingestion ? ingestion.state : '';
      } catch (_) {
        panel.querySelector('.setup-stage').textContent = 'Unable to refresh progress. Check that the backend is running, then reload.';
      }
    };
    update();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
