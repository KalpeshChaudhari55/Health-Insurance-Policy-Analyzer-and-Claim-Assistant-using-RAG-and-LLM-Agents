const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));

const verdictClass = verdict => String(verdict || '').replace(/[^A-Z_]/g, '');
const citationLabel = item => {
  if (item.reference) return item.reference;
  const match = String(item.clause_id || '').match(/^([A-Za-z0-9_-]+)\.(\d+)$/);
  const section = String(item.section || '');
  const sectionSlug = section.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
  return match && sectionSlug.startsWith(match[1].toLowerCase())
    ? `${section} · item ${match[2]}` : `Clause ${item.clause_id || ''}`;
};

async function loadPolicies() {
  const response = await fetch('/api/policies');
  const policies = await response.json();
  const list = document.querySelector('#policies');
  list.innerHTML = policies.map(policy => `
    <div class="policy">
      <span>${esc(policy.source)}</span>
      <span class="muted">${esc(policy.chunks)} sections</span>
      <button data-remove="${esc(policy.source)}" type="button">Remove</button>
    </div>`).join('') || '<p class="muted">No policy uploaded yet.</p>';
  document.querySelector('#analyze').disabled = policies.length === 0;
  list.querySelectorAll('[data-remove]').forEach(button => {
    button.onclick = async () => {
      const response = await fetch(`/api/policies/${encodeURIComponent(button.dataset.remove)}`, { method: 'DELETE' });
      if (response.ok) {
        document.querySelector('#result').innerHTML = '';
        await loadPolicies();
      }
    };
  });
}

document.querySelectorAll('.chips button').forEach(button => {
  button.onclick = () => { document.querySelector('#question').value = button.textContent; };
});

document.querySelector('#file').onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  const message = document.querySelector('#upload-message');
  message.textContent = `Reading ${file.name}…`;
  try {
    const response = await fetch('/api/upload', { method: 'POST', body: form });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'The policy could not be read.');
    message.textContent = `${data.source} is ready. Ask a question about its wording.`;
    await loadPolicies();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    event.target.value = '';
  }
};

document.querySelector('#analyze').onclick = async () => {
  const question = document.querySelector('#question').value.trim();
  const output = document.querySelector('#result');
  const button = document.querySelector('#analyze');
  if (!question) {
    output.innerHTML = '<p class="inline-error">Type a question about the uploaded policy first.</p>';
    return;
  }
  button.disabled = true;
  output.innerHTML = '<section class="report"><p><span class="spinner"></span> Looking for relevant wording in your policy…</p></section>';
  const payload = {
    question,
    policy_start: document.querySelector('#start').value || null,
    treatment_date: document.querySelector('#date').value || null,
    claim_type: document.querySelector('#type').value || null,
    is_accident: document.querySelector('#accident').checked,
    is_pre_existing: document.querySelector('#pre').checked
  };
  try {
    const response = await fetch('/api/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Analysis could not be completed.');

    const evidence = data.citations?.length ? data.citations.map(item => `
      <article class="evidence-card">
        <div class="evidence-heading">
          <strong>${esc(citationLabel(item))}${item.title ? ` — ${esc(item.title)}` : ''}</strong>
          <span>${esc(item.source)}${item.page ? ` · page${item.page_end && item.page_end !== item.page ? 's' : ''} ${esc(item.page)}${item.page_end && item.page_end !== item.page ? `–${esc(item.page_end)}` : ''}` : ''}</span>
        </div>
        <blockquote>${esc(item.text)}</blockquote>
      </article>`).join('') : '<p class="muted">No supporting passage was located. The result does not establish that the treatment is covered or excluded.</p>';

    const nextSteps = (data.next_steps || []).map(step => `<li>${esc(step)}</li>`).join('');
    const checklist = data.checklist?.length ? `
      <div class="report-block"><h3>Documents the policy asks you to submit</h3>
        <ul>${data.checklist.map(item => `<li>${esc(item)}</li>`).join('')}</ul>
        ${(data.checklist_sources || []).map(item => `<p class="muted">Source: ${esc(item.source)}${item.page ? ` · page${item.page_end && item.page_end !== item.page ? 's' : ''} ${esc(item.page)}${item.page_end && item.page_end !== item.page ? `–${esc(item.page_end)}` : ''}` : ''} · ${esc(citationLabel(item))}</p><blockquote>${esc(item.text)}</blockquote>`).join('')}
      </div>` : '<div class="report-block"><h3>Claim documents</h3><p class="muted">No claim-document list was identified in the uploaded policy.</p></div>';
    const checks = (data.checks || []).map(check => {
      const name = check.name === 'check_exclusions' ? 'Exclusions' : check.name === 'check_waiting_period' ? 'Waiting period' : 'Claim documents';
      const status = ({
        excluded: 'A matching exclusion was found', not_found: 'No matching exclusion was found',
        exception_may_apply: 'An exception may apply', unknown: 'Could not be determined from the details provided',
        not_satisfied: 'The waiting period appears incomplete', satisfied: 'The waiting period appears complete', info: 'Policy information found'
      })[check.status] || 'Checked';
      return `<li><strong>${name}:</strong> ${status}. ${esc(check.summary)}</li>`;
    }).join('');

    output.innerHTML = `
      <section class="report">
        <div class="report-topline"><span class="badge ${verdictClass(data.verdict)}">${esc(data.status_label || data.verdict.replaceAll('_', ' '))}</span><span class="muted">Based on the policy you uploaded</span></div>
        <div class="report-block"><h2>Answer in plain language</h2><p class="plain-answer">${esc(data.plain_language || data.answer)}</p></div>
        <div class="report-block"><h3>What the policy says</h3>${evidence}</div>
        ${data.conditions?.length ? `<div class="report-block"><h3>Conditions to keep in mind</h3><ul>${data.conditions.map(item => `<li>${esc(item)}</li>`).join('')}</ul></div>` : ''}
        ${checklist}
        ${nextSteps ? `<div class="report-block"><h3>What you can do next</h3><ol>${nextSteps}</ol></div>` : ''}
        ${data.warning ? `<p class="inline-error">${esc(data.warning)}</p>` : ''}
        <details class="technical-details"><summary>How the app checked this</summary><p>The app searched the uploaded policy for wording related to your question and checked the relevant exclusions, waiting periods, or claim-document sections. The quoted passages above show the source used.</p><ul>${checks}</ul><p class="muted">Analysis mode: ${esc(data.mode)}. This is a guide to the policy wording, not a claim approval.</p></details>
      </section>`;
  } catch (error) {
    output.innerHTML = `<p class="inline-error">${esc(error.message)}</p>`;
  } finally {
    button.disabled = (await (await fetch('/api/policies')).json()).length === 0;
  }
};

loadPolicies();
