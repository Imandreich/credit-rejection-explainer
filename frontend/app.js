const form = document.querySelector('#applicationForm');
const formCard = document.querySelector('#formCard');
const resultCard = document.querySelector('#resultCard');
const formAlert = document.querySelector('#formAlert');
const submitButton = document.querySelector('#submitButton');
const retryButton = document.querySelector('#retryButton');
const resetButton = document.querySelector('#resetButton');
const backToFormButton = document.querySelector('#backToFormButton');
const demoControls = document.querySelector('#demoControls');
const demoMode = new URLSearchParams(location.search).get('demo') === '1';
const apiBase = (document.querySelector('meta[name="api-base-url"]')?.content || '').replace(/\/$/, '');
const apiRoot = `${apiBase}/api/v1`;
const requestTimeoutMs = 30_000;

const copy = {
  validation: 'Проверьте заполненные поля и попробуйте ещё раз.',
  limited: 'Слишком много попыток. Подождите немного и попробуйте снова.',
  scoring: 'Сейчас не удалось обработать заявку. Решение не получено. Попробуйте отправить её позже.',
  network: 'Не удалось связаться с сервисом. Проверьте подключение и повторите запрос.',
  malformed: 'Сервис вернул ответ, который не удалось обработать. Попробуйте позже.'
};

class ApiError extends Error {
  constructor(message, { status = 0, code = '', fields = [], requestId = '', retryable = false, retryAfter = '' } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = Array.isArray(fields) ? fields : [];
    this.requestId = requestId;
    this.retryable = retryable;
    this.retryAfter = retryAfter;
  }
}

function makeSessionId() {
  try {
    const stored = sessionStorage.getItem('explainer-session-id');
    if (stored) return stored;
    const value = crypto.randomUUID?.() || `session-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    sessionStorage.setItem('explainer-session-id', value);
    return value;
  } catch {
    return `session-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }
}

const sessionId = makeSessionId();

function setLoading(button, loading, label) {
  button.disabled = loading;
  button.classList.toggle('is-loading', loading);
  if (label) button.querySelector('.button-label').textContent = label;
}

function clearFieldErrors() {
  form.querySelectorAll('.field-error').forEach((node) => { node.textContent = ''; });
  form.querySelectorAll('[aria-invalid="true"]').forEach((node) => node.removeAttribute('aria-invalid'));
}

function clearFormAlert() {
  formAlert.hidden = true;
  formAlert.textContent = '';
}

function showFormAlert(message) {
  formAlert.textContent = message;
  formAlert.hidden = false;
}

function applyFieldErrors(fields) {
  let firstInvalid = null;
  fields.forEach((item) => {
    const input = Array.from(form.elements).find((element) => element.name === item?.field);
    if (!input) return;
    input.setAttribute('aria-invalid', 'true');
    const message = form.querySelector(`[data-error-for="${input.name}"]`);
    if (message) message.textContent = item.message || 'Проверьте значение.';
    firstInvalid ||= input;
  });
  firstInvalid?.focus();
}

function toApplicant() {
  const names = [
    'monthly_income', 'credit_amount', 'annuity', 'employment_years', 'age',
    'dependents', 'children', 'credit_score', 'income_score', 'client_score'
  ];
  return Object.fromEntries(names.map((name) => [name, Number(form.elements.namedItem(name).value)]));
}

function applicantErrors(applicant) {
  const errors = [];

  if (applicant.annuity > applicant.monthly_income) {
    errors.push({ field: 'annuity', message: 'Укажите платёж в пределах ежемесячного дохода.' });
  }
  if (applicant.employment_years > applicant.age) {
    errors.push({ field: 'employment_years', message: 'Укажите стаж работы в пределах указанного возраста.' });
  }
  if (applicant.children > applicant.dependents) {
    errors.push({ field: 'children', message: 'Укажите число детей в пределах общего числа членов семьи.' });
  }

  return errors;
}

function retryAfterLabel(value) {
  if (!value) return '';
  const seconds = Number(value);
  if (Number.isFinite(seconds)) return ` Повторите попытку через ${Math.max(1, Math.ceil(seconds))} сек.`;
  const date = Date.parse(value);
  if (Number.isFinite(date)) return ` Повторите попытку через ${Math.max(1, Math.ceil((date - Date.now()) / 1000))} сек.`;
  return '';
}

async function requestJson(path, options = {}) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), requestTimeoutMs);
  let response;
  try {
    response = await fetch(`${apiRoot}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-Session-Id': sessionId,
        ...options.headers
      }
    });
  } catch (error) {
    const message = error.name === 'AbortError' ? copy.network : copy.network;
    throw new ApiError(message, { retryable: true });
  } finally {
    window.clearTimeout(timeout);
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const problem = payload?.error || {};
    const code = problem.code || '';
    const retryAfter = response.headers.get('Retry-After') || '';
    let message = copy.scoring;
    if (response.status === 422 || code === 'VALIDATION_ERROR') message = copy.validation;
    else if (response.status === 429 || code === 'RATE_LIMITED') message = copy.limited + retryAfterLabel(retryAfter);
    else if (response.status >= 500 || ['SCORING_UNAVAILABLE', 'PIPELINE_TIMEOUT', 'INTERNAL_ERROR'].includes(code)) message = copy.scoring;
    throw new ApiError(message, {
      status: response.status,
      code,
      fields: problem.fields,
      requestId: problem.request_id || '',
      retryable: Boolean(problem.retryable),
      retryAfter
    });
  }
  if (!payload || typeof payload !== 'object') throw new ApiError(copy.malformed, { status: response.status });
  return payload;
}

function factorsFor(explanation) {
  if (!Array.isArray(explanation?.factors)) return [];
  return explanation.factors.map((factor) => {
    if (typeof factor === 'string') return factor.trim();
    return String(factor?.label || factor?.code || '').trim();
  }).filter(Boolean);
}

function showDemoControls() {
  demoControls.hidden = !demoMode;
}

function renderResult(response) {
  const decision = response?.decision;
  const explanation = response?.explanation || {};
  const mode = explanation.mode;
  const declined = decision === 'declined';
  const approved = decision === 'approved';

  resultCard.className = `result-card ${approved ? 'approved' : declined ? 'declined' : ''}`.trim();
  document.querySelector('#resultKicker').textContent = approved ? 'РЕЗУЛЬТАТ РАЗБОРА' : 'РЕЗУЛЬТАТ РАЗБОРА';
  document.querySelector('#resultTitle').textContent = approved
    ? 'Модель оценила риск как пониженный'
    : declined ? 'Модель оценила риск как повышенный' : 'Не удалось получить результат';

  const safeDefaults = {
    approved: 'Модель оценила риск как пониженный.',
    no_reasons: 'Сейчас мы не можем предоставить подробное объяснение. Оценка риска сохранена.',
    unavailable: 'Оценка риска сохранена. Объяснение можно запросить повторно позже.'
  };
  document.querySelector('#resultText').textContent = explanation.text || safeDefaults[mode] || '';

  const mark = document.querySelector('#resultMark');
  mark.innerHTML = approved
    ? '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m5 12.5 4.2 4.2L19 7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    : '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 8v5m0 3h.01M10.3 3.8 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3l-7.5-13.2a2 2 0 0 0-3.4 0Z" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  const factors = factorsFor(explanation);
  const factorBlock = document.querySelector('#factorBlock');
  const factorList = document.querySelector('#factorList');
  factorList.replaceChildren();
  factors.forEach((label) => {
    const chip = document.createElement('span');
    chip.className = 'factor-chip';
    chip.textContent = label;
    factorList.append(chip);
  });
  factorBlock.hidden = !declined || factors.length === 0;

  const notice = document.querySelector('#resultNotice');
  notice.hidden = true;
  notice.textContent = '';
  if (declined && mode === 'unavailable') {
    notice.hidden = false;
    notice.textContent = 'Объяснение временно недоступно. Оценка риска сохранена. Вы можете повторить запрос позже.';
  } else if (declined && mode === 'no_reasons') {
    notice.hidden = false;
    notice.textContent = 'Подробное объяснение для этой оценки недоступно.';
  }

  const meta = document.querySelector('#resultMeta');
  meta.hidden = !response.application_id;
  meta.textContent = response.application_id ? `Номер разбора: ${response.application_id}` : '';

  const canRetry = declined && mode === 'unavailable' && explanation.retryable === true && Boolean(response.application_id);
  retryButton.hidden = !canRetry;
  retryButton.dataset.action = 'explanation';
  setLoading(retryButton, false, 'Повторить объяснение');
  const explanationUnavailable = mode === 'unavailable';
  backToFormButton.hidden = !explanationUnavailable;
  resetButton.hidden = explanationUnavailable;
  resultCard.classList.remove('service-error');
  showDemoControls();
  resultCard.hidden = false;
  formCard.hidden = true;
  resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function renderServiceError(error) {
  clearFormAlert();
  resultCard.className = 'result-card service-error';
  document.querySelector('#resultKicker').textContent = 'СЕРВИС ВРЕМЕННО НЕДОСТУПЕН';
  document.querySelector('#resultTitle').textContent = 'Не удалось получить результат';
  document.querySelector('#resultText').textContent = error.message || copy.scoring;
  document.querySelector('#resultMark').innerHTML = '';
  document.querySelector('#factorBlock').hidden = true;
  const notice = document.querySelector('#resultNotice');
  notice.hidden = !error.requestId;
  notice.textContent = error.requestId ? `Код обращения: ${error.requestId}` : '';
  const meta = document.querySelector('#resultMeta');
  meta.hidden = true;
  meta.textContent = '';
  retryButton.hidden = !error.retryable;
  retryButton.dataset.action = 'application';
  setLoading(retryButton, false, 'Повторить запрос');
  backToFormButton.hidden = false;
  resetButton.hidden = true;
  showDemoControls();
  resultCard.hidden = false;
  formCard.hidden = true;
  resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

const demoResponses = {
  approved: { decision: 'approved', explanation: { mode: 'approved', text: 'Модель оценила риск как пониженный.', factors: [], retryable: false } },
  generated: { decision: 'declined', explanation: { mode: 'generated', text: 'На оценку риска повлияли кредитная история и текущая долговая нагрузка.', factors: [{ code: 'CREDIT_HISTORY', label: 'Кредитная история' }, { code: 'DEBT_RATIO', label: 'Долговая нагрузка' }], retryable: false } },
  template: { decision: 'declined', explanation: { mode: 'template', text: 'После анализа данных модель оценила риск как повышенный. Среди факторов оценки — долговая нагрузка.', factors: [{ code: 'DEBT_RATIO', label: 'Долговая нагрузка' }], retryable: false } },
  no_reasons: { decision: 'declined', explanation: { mode: 'no_reasons', text: '', factors: [], retryable: false } },
  unavailable: { decision: 'declined', application_id: '1042', explanation: { mode: 'unavailable', text: null, factors: [], retryable: true } }
};

let lastApplicant = null;
let activeApplicationId = '';

async function submitApplicant(applicant) {
  clearFieldErrors();
  clearFormAlert();
  setLoading(submitButton, true, 'Анализируем анкету');
  lastApplicant = applicant;
  try {
    const response = await requestJson('/applications', {
      method: 'POST',
      body: JSON.stringify({ applicant })
    });
    activeApplicationId = response.application_id || '';
    if (!['approved', 'declined'].includes(response.decision) || !response.explanation?.mode) {
      throw new ApiError(copy.malformed, { status: 200 });
    }
    renderResult(response);
  } catch (error) {
    if (error.status === 422 || error.code === 'VALIDATION_ERROR') {
      showForm();
      showFormAlert(copy.validation);
      applyFieldErrors(error.fields);
    } else if (error.status === 429 || error.code === 'RATE_LIMITED') {
      showForm();
      showFormAlert(error.message);
    } else {
      renderServiceError(error);
    }
  } finally {
    setLoading(submitButton, false, 'Получить объяснение');
  }
}

form.addEventListener('input', (event) => {
  const input = event.target;
  if (input.matches('input[type="number"]')) {
    input.removeAttribute('aria-invalid');
    const error = form.querySelector(`[data-error-for="${input.name}"]`);
    if (error) error.textContent = '';
    if (!form.querySelector('[aria-invalid="true"]')) clearFormAlert();
  }
});

form.addEventListener('submit', (event) => {
  event.preventDefault();
  clearFieldErrors();
  clearFormAlert();
  if (!form.reportValidity()) return;

  const applicant = toApplicant();
  const errors = applicantErrors(applicant);
  if (errors.length) {
    showFormAlert(copy.validation);
    applyFieldErrors(errors);
    return;
  }

  const consent = document.querySelector('#consent');
  if (!consent.checked) {
    consent.setAttribute('aria-invalid', 'true');
    showFormAlert('Подтвердите, что результат отражает оценку модели по данным анкеты.');
    consent.focus();
    return;
  }
  if (demoMode) {
    const scenario = document.querySelector('#demoScenario').value;
    if (scenario === 'error') {
      renderServiceError(new ApiError(copy.scoring, { status: 503, retryable: true }));
      return;
    }
    activeApplicationId = demoResponses[scenario].application_id || '1042';
    renderResult({ ...demoResponses[scenario], application_id: activeApplicationId });
    return;
  }
  submitApplicant(applicant);
});

retryButton.addEventListener('click', async () => {
  if (demoMode) {
    const scenario = document.querySelector('#demoScenario').value;
    if (scenario === 'unavailable' || scenario === 'error') {
      document.querySelector('#demoScenario').value = 'generated';
      renderResult(demoResponses.generated);
    }
    return;
  }

  if (retryButton.dataset.action === 'application') {
    if (!lastApplicant) return;
    backToFormButton.disabled = true;
    setLoading(retryButton, true);
    try {
      await submitApplicant(lastApplicant);
    } finally {
      backToFormButton.disabled = false;
      setLoading(retryButton, false);
    }
    return;
  }
  if (!activeApplicationId) return;

  backToFormButton.disabled = true;
  setLoading(retryButton, true, 'Запрашиваем объяснение');
  const notice = document.querySelector('#resultNotice');
  notice.hidden = true;
  try {
    const response = await requestJson(`/applications/${encodeURIComponent(activeApplicationId)}/explanation/retry`, { method: 'POST', body: '{}' });
    const explanation = response.explanation || response;
    renderResult({
      application_id: response.application_id || activeApplicationId,
      decision: response.decision || 'declined',
      explanation
    });
  } catch {
    notice.hidden = false;
    notice.textContent = 'Не удалось получить объяснение. Оценка риска сохранена. Попробуйте ещё раз позже.';
    setLoading(retryButton, false, 'Повторить объяснение');
  } finally {
    backToFormButton.disabled = false;
  }
});

function showForm() {
  if (!formCard.hidden) return;
  resultCard.hidden = true;
  formCard.hidden = false;
  document.querySelector('#application').scrollIntoView({ behavior: 'smooth', block: 'start' });
  document.querySelector('#income').focus({ preventScroll: true });
}

backToFormButton.addEventListener('click', showForm);

resetButton.addEventListener('click', () => {
  form.reset();
  activeApplicationId = '';
  lastApplicant = null;
  clearFieldErrors();
  clearFormAlert();
  showForm();
});

document.querySelector('#demoScenario').addEventListener('change', (event) => {
  if (!demoMode || resultCard.hidden) return;
  const scenario = event.target.value;
  if (scenario === 'error') {
    renderServiceError(new ApiError(copy.scoring, { status: 503, retryable: true }));
  } else {
    activeApplicationId = demoResponses[scenario].application_id || '1042';
    renderResult({ ...demoResponses[scenario], application_id: activeApplicationId });
  }
});

if (demoMode) {
  document.querySelector('#previewLabel').hidden = false;
  demoControls.hidden = false;
}
