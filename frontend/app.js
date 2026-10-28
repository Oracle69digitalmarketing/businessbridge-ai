let businessData = null;

// API base URL configuration - can be overridden by setting window.API_BASE_URL before loading this script
// Example: <script>window.API_BASE_URL = 'https://my-backend.onrender.com';</script>
// Defaults to local development backend
const API_BASE_URL = (typeof window !== 'undefined' && window.API_BASE_URL) || 'http://127.0.0.1:8000';

const EMPLOYEE_TOPICS = [
  'leave', 'vacation', 'holiday', 'absence', 'request', 'procedure', 'policy', 'employees', 'staff'
];

const CUSTOMER_TOPICS = [
  'faq', 'frequently asked', 'product', 'service', 'delivery', 'return', 'support', 'hours', 'opening', 'contact'
];

let currentMode = 'employee';
let inFlightRequest = false;

async function loadBusinessData() {
  try {
    const resp = await fetch('./sample-business.json');
    if (!resp.ok) throw new Error(`Failed to load business data: ${resp.status}`);
    businessData = await resp.json();
  } catch (err) {
    console.error('Failed to load business data:', err);
    displayMessage('Error: Could not load business knowledge. Please refresh the page.', false);
  }
}

function classifyTopic(message) {
  const lower = message.toLowerCase();
  const employeeMatches = EMPLOYEE_TOPICS.filter(t => lower.includes(t)).length;
  const customerMatches = CUSTOMER_TOPICS.filter(t => lower.includes(t)).length;
  return employeeMatches > customerMatches ? 'employee' : 'customer';
}

function findBestMatch(lower, knowledge) {
  let bestMatch = null;
  let bestScore = 0;

  for (const [topic, answers] of Object.entries(knowledge)) {
    const topicWords = topic.toLowerCase().split(/\s+/);
    const matchingWords = topicWords.filter(word => lower.includes(word));
    const score = matchingWords.length;

    if (score > bestScore) {
      bestScore = score;
      bestMatch = answers ? answers[0] : null;
    }
  }

  return bestMatch || null;
}

function findAnswer(message, mode) {
  if (!message || message.trim() === '') return null;

  const lower = message.toLowerCase().trim();

  if (mode === 'employee') {
    return findBestMatch(lower, businessData.employee);
  } else {
    return findBestMatch(lower, businessData.customer);
  }
}

function displayMessage(content, isUser) {
  const messagesDiv = document.getElementById('messages');
  if (!messagesDiv) return;
  const msgDiv = document.createElement('div');
  msgDiv.className = `message ${isUser ? 'user' : 'assistant'}`;

  const msgContent = document.createElement('div');
  msgContent.className = 'message-content';
  msgContent.textContent = content;

  msgDiv.appendChild(msgContent);
  messagesDiv.appendChild(msgDiv);
  messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

function showLoading(show) {
  const inputArea = document.querySelector('.input-area');
  const sendBtn = document.getElementById('send-btn');
  const userInput = document.getElementById('user-input');

  if (!inputArea || !sendBtn || !userInput) return;

  if (show) {
    inputArea.classList.add('loading');
    sendBtn.disabled = true;
    sendBtn.textContent = 'Sending...';
    userInput.disabled = true;
  } else {
    inputArea.classList.remove('loading');
    sendBtn.disabled = false;
    sendBtn.textContent = 'Send';
    userInput.disabled = false;
  }
}

function showAnswer(answer, mode) {
  if (!answer) {
    const modeSpecific = mode === 'employee'
      ? 'Contact HR for employee-related questions.'
      : 'I\'m sorry, I don\'t have an answer for that.';
    displayMessage(modeSpecific, false);
    return;
  }
  displayMessage(answer, false);
}

function showError(message) {
  displayMessage(`Error: ${message}`, false);
}

function updateModeUI() {
  const employeeBtn = document.querySelector('[data-mode="employee"]');
  const customerBtn = document.querySelector('[data-mode="customer"]');
  if (employeeBtn) employeeBtn.classList.toggle('active', currentMode === 'employee');
  if (customerBtn) customerBtn.classList.toggle('active', currentMode === 'customer');
  renderSuggestedQuestions(currentMode);
}

function setMode(mode) {
  if (mode !== 'employee' && mode !== 'customer') return;
  currentMode = mode;
  updateModeUI();
}

async function handleSend() {
  const input = document.getElementById('user-input');
  if (!input) return;

  const message = input.value.trim();
  if (!message) return;

  if (inFlightRequest) return;
  inFlightRequest = true;

  displayMessage(message, true);
  input.value = '';
  showLoading(true);

  try {
    const resp = await fetch(`${API_BASE_URL}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, mode: currentMode })
    });

    if (!resp.ok) {
      // Employee-mode auth failures (401/403) carry a clear JSON message.
      // The frontend never sends credentials; it only surfaces the reason.
      let userMessage = null;
      if (resp.status === 401 || resp.status === 403) {
        try {
          const body = await resp.json();
          if (body && (body.answer || body.detail)) {
            userMessage = body.answer || body.detail;
          }
        } catch (parseErr) {
          // Non-JSON error body; fall through to the default message below.
        }
        if (!userMessage) {
          userMessage = resp.status === 401
            ? 'Employee mode requires valid credentials.'
            : 'Employee mode is currently unavailable.';
        }
      }
      const httpErr = new Error(`HTTP ${resp.status}: ${resp.statusText}`);
      httpErr.userMessage = userMessage;
      throw httpErr;
    }

    const data = await resp.json();
    showAnswer(data.answer, data.mode);
  } catch (err) {
    console.error('Request failed:', err);
    if (err instanceof TypeError && err.message.includes('fetch')) {
      showError(`Cannot connect to backend at ${API_BASE_URL}. Is the server running?`);
    } else if (err.userMessage) {
      showError(err.userMessage);
    } else {
      showError('Failed to get an answer. Please try again.');
    }
  } finally {
    showLoading(false);
    inFlightRequest = false;
  }
}

function handleClear() {
  const messagesDiv = document.getElementById('messages');
  const suggestionsDiv = document.getElementById('suggested-questions');
  if (messagesDiv) messagesDiv.innerHTML = '';
  if (suggestionsDiv) suggestionsDiv.innerHTML = '';
}

function getDisplayQuestion(topic) {
  return topic.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

function renderSuggestedQuestions(mode) {
  if (!businessData) return;
  const knowledge = mode === 'employee' ? businessData.employee : businessData.customer;
  const questions = Object.keys(knowledge).slice(0, 4);

  const suggestionsDiv = document.getElementById('suggested-questions');
  if (!suggestionsDiv) return;
  suggestionsDiv.innerHTML = '';

  questions.forEach(topic => {
    const answers = knowledge[topic];
    if (Array.isArray(answers)) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = getDisplayQuestion(topic);
      btn.addEventListener('click', () => {
        const input = document.getElementById('user-input');
        if (input) {
          input.value = getDisplayQuestion(topic);
          handleSend();
        }
      });
      suggestionsDiv.appendChild(btn);
    }
  });
}

function initModeButtons() {
  const employeeBtn = document.querySelector('[data-mode="employee"]');
  const customerBtn = document.querySelector('[data-mode="customer"]');

  if (employeeBtn) {
    employeeBtn.addEventListener('click', () => setMode('employee'));
  }
  if (customerBtn) {
    customerBtn.addEventListener('click', () => setMode('customer'));
  }
}

function init() {
  initModeButtons();

  const sendBtn = document.getElementById('send-btn');
  if (sendBtn) {
    sendBtn.addEventListener('click', handleSend);
  }

  const userInput = document.getElementById('user-input');
  if (userInput) {
    userInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleSend();
    });
  }

  const clearBtn = document.getElementById('clear-btn');
  if (clearBtn) {
    clearBtn.addEventListener('click', handleClear);
  }

  updateModeUI();
  loadBusinessData();
}

init();