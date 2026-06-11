/**
 * UREG Framework — Landing Page JavaScript
 * Interactive demo simulator, terminal animation,
 * scroll reveals, D(f) chart, and chaos toggles.
 */

/* ─── Nav scroll effect ─────────────────────────────────── */
const nav = document.getElementById('nav');
window.addEventListener('scroll', () => {
  nav.classList.toggle('scrolled', window.scrollY > 40);
});

/* ─── Mobile menu ──────────────────────────────────────── */
const menuBtn = document.getElementById('menu-btn');
const mobileMenu = document.getElementById('mobile-menu');
let menuOpen = false;

function toggleMenu() {
  menuOpen = !menuOpen;
  mobileMenu.classList.toggle('open', menuOpen);
  menuBtn.textContent = menuOpen ? 'CLOSE' : 'MENU ●';
  document.body.style.overflow = menuOpen ? 'hidden' : '';
}

function closeMenu() {
  menuOpen = false;
  mobileMenu.classList.remove('open');
  menuBtn.textContent = 'MENU ●';
  document.body.style.overflow = '';
}

menuBtn.addEventListener('click', toggleMenu);

/* ─── Scroll reveal ─────────────────────────────────────── */
const revealElements = document.querySelectorAll(
  '.taxonomy-card, .arch-service-card, .formula-term, .step-card, ' +
  '.paper-section-card, .policy-item, .endpoint-link'
);

revealElements.forEach(el => el.classList.add('reveal'));

const revealObserver = new IntersectionObserver(
  (entries) => {
    entries.forEach((entry, i) => {
      if (entry.isIntersecting) {
        setTimeout(() => {
          entry.target.classList.add('visible');
        }, (entry.target.dataset.delay || 0) * 80);
        revealObserver.unobserve(entry.target);
      }
    });
  },
  { threshold: 0.1, rootMargin: '0px 0px -40px 0px' }
);

revealElements.forEach((el, i) => {
  el.dataset.delay = i % 5;
  revealObserver.observe(el);
});

/* ─── D(f) bar animation ─────────────────────────────────── */
const dfFill = document.getElementById('df-fill');
const dfValue = document.getElementById('df-value');

function animateDfBar(value) {
  dfFill.style.width = `${value * 100}%`;
  dfValue.textContent = `D(f) = ${value.toFixed(2)}`;
  const pct = value * 100;
  if (pct > 65) dfValue.style.color = '#ef4444';
  else if (pct > 35) dfValue.style.color = '#fbbf24';
  else dfValue.style.color = '#10b981';
}

// Animate on scroll
const formulaSection = document.querySelector('.formula-card');
if (formulaSection) {
  const formulaObs = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) {
      setTimeout(() => animateDfBar(0.73), 300);
    }
  }, { threshold: 0.5 });
  formulaObs.observe(formulaSection);
}

/* ─── Demo Simulator ─────────────────────────────────────── */
let requestCount = 0;
const dfHistory = [];
const responsesContainer = document.getElementById('demo-responses');
const responseCount = document.getElementById('response-count');

// Oracle status distribution (matching Class X probabilities)
const ORACLE_DIST = [
  ...Array(70).fill({ status: 'verified', label: 'normal', cls: 'oracle-normal', latency: () => Math.round(80 + Math.random() * 180) }),
  ...Array(15).fill({ status: 'verified_slow', label: 'spike', cls: 'oracle-spike', latency: () => Math.round(2000 + Math.random() * 3000) }),
  ...Array(10).fill({ status: 'verified_degraded', label: 'high', cls: 'oracle-spike', latency: () => Math.round(5000 + Math.random() * 5000) }),
  ...Array(5).fill({ status: 'timeout', label: 'timeout', cls: 'oracle-timeout', latency: () => Math.round(10000 + Math.random() * 2000) }),
];

const WORKER_ORDERS = [
  ['A', 'B', 'C'], ['A', 'C', 'B'], ['B', 'A', 'C'],
  ['B', 'C', 'A'], ['C', 'A', 'B'], ['C', 'B', 'A'],
];

function randBetween(a, b) { return a + Math.random() * (b - a); }

function simulateNdResult() {
  const toggleX = document.getElementById('toggle-x').checked;
  const toggleT = document.getElementById('toggle-t').checked;
  const toggleL = document.getElementById('toggle-l').checked;
  const toggleI = document.getElementById('toggle-i').checked;

  // Oracle (Class X)
  let oraclePick = toggleX
    ? ORACLE_DIST[Math.floor(Math.random() * 100)]
    : { status: 'verified', label: 'normal', cls: 'oracle-normal', latency: () => 95 };

  // Worker order (Class T)
  const workerOrder = toggleT
    ? WORKER_ORDERS[Math.floor(Math.random() * 6)]
    : ['A', 'B', 'C'];

  // Lost updates (Class L)
  const expected = 20;
  const lost = toggleL ? Math.floor(Math.random() * 8) : 0;
  const actual = expected - lost;

  // Fraud score (Class I)
  const fraudScores = toggleI
    ? Array.from({ length: 5 }, () => +(0.6 + randBetween(-0.18, 0.25)).toFixed(4))
    : Array(5).fill(0.8142);
  const fraudMean = +(fraudScores.reduce((a, b) => a + b, 0) / 5).toFixed(4);
  const fraudVar = +(fraudScores.reduce((s, v) => s + Math.pow(v - fraudMean, 2), 0) / 5).toFixed(6);

  // Simulated D(f)
  const pathDiv = toggleT ? (Math.random() > 0.5 ? randBetween(0.3, 0.9) : 0) : 0;
  const outDiv = (toggleI || toggleX) ? randBetween(0.2, 0.8) : 0;
  const timingDiv = oraclePick.label === 'timeout' ? randBetween(0.7, 1.0) :
                    oraclePick.label === 'spike' ? randBetween(0.4, 0.7) :
                    randBetween(0.05, 0.3);
  const df = Math.min(0.4 * pathDiv + 0.4 * outDiv + 0.2 * timingDiv, 1.0);

  const ndClasses = [];
  if (toggleX) ndClasses.push('X');
  if (toggleT) ndClasses.push('T');
  if (toggleL && lost > 0) ndClasses.push('L');
  if (toggleI) ndClasses.push('I');

  return {
    id: `req-${(++requestCount).toString().padStart(4, '0')}`,
    oracle: oraclePick,
    workerOrder,
    actual, lost, expected,
    fraudMean, fraudVar,
    latencyMs: oraclePick.latency(),
    ndClasses,
    df: +df.toFixed(3),
  };
}

function buildResponseItem(res) {
  const classChips = res.ndClasses.map(c =>
    `<span class="ri-chip chip-${c.toLowerCase()}">Class ${c}</span>`
  ).join('');

  const dfColor = res.df > 0.65 ? '#ef4444' : res.df > 0.35 ? '#f59e0b' : '#10b981';

  return `
    <div class="response-item ${res.oracle.cls}">
      <div class="ri-header">
        <span class="ri-id">${res.id}</span>
        <span class="ri-time">${res.latencyMs}ms</span>
      </div>
      <div style="font-size:0.73rem;color:#6b7280;margin-bottom:4px;">
        oracle: <b>${res.oracle.status}</b> &nbsp; order: <b>${res.workerOrder.join('→')}</b>
      </div>
      <div style="font-size:0.73rem;color:#6b7280;margin-bottom:6px;">
        fraud_score: <b>${res.fraudMean}</b> &nbsp; lost_updates: <b>${res.lost}/${res.expected}</b>
      </div>
      <div class="ri-row">
        ${classChips}
        <span class="ri-score" style="color:${dfColor};margin-left:auto;">D(f)=${res.df}</span>
      </div>
    </div>
  `;
}

function updateMetrics() {
  if (dfHistory.length === 0) return;
  const avgDf = (dfHistory.reduce((a, b) => a + b, 0) / dfHistory.length).toFixed(3);
  document.getElementById('lm-df').textContent = avgDf;

  const responses = document.querySelectorAll('.response-item');
  const orders = new Set([...responses].map(r => {
    const orderEl = r.querySelector('b:nth-child(2)');
    return orderEl ? orderEl.textContent : '';
  }));
  document.getElementById('lm-paths').textContent = `${orders.size} unique`;

  // Output variations (unique fraud score means)
  const scores = new Set([...responses].map(r => {
    const scoreEl = r.querySelectorAll('b')[2];
    return scoreEl ? scoreEl.textContent : '';
  }));
  document.getElementById('lm-outputs').textContent = `${scores.size} unique`;

  // Lost updates
  const lostVals = [...responses].map(r => {
    const el = r.querySelectorAll('b')[3];
    if (!el) return 0;
    const parts = el.textContent.split('/');
    return parseInt(parts[0]) || 0;
  });
  const avgLost = lostVals.length ? (lostVals.reduce((a,b)=>a+b,0)/lostVals.length).toFixed(1) : '—';
  document.getElementById('lm-lost').textContent = avgLost;

  // Oracle
  const oracleTypes = [...responses].map(r => {
    const el = r.querySelectorAll('b')[0];
    return el ? el.textContent : '';
  });
  const timeouts = oracleTypes.filter(o => o === 'timeout').length;
  document.getElementById('lm-oracle').textContent = `${timeouts} timeout${timeouts !== 1 ? 's' : ''}`;

  // Draw mini chart
  drawMiniChart();
}

function drawMiniChart() {
  const canvas = document.getElementById('df-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.offsetWidth;
  const h = canvas.offsetHeight;
  canvas.width = w;
  canvas.height = h;

  const data = dfHistory.slice(-40);
  if (data.length < 2) return;

  ctx.clearRect(0, 0, w, h);

  // Gradient fill
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, 'rgba(0,87,255,0.2)');
  grad.addColorStop(1, 'rgba(0,87,255,0)');

  const step = w / (data.length - 1);
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = i * step;
    const y = h - (v * h * 0.9) - h * 0.05;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  ctx.strokeStyle = '#0057ff';
  ctx.lineWidth = 2;
  ctx.lineJoin = 'round';
  ctx.stroke();

  ctx.lineTo(w, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  // Threshold line at 0.65
  const threshY = h - (0.65 * h * 0.9) - h * 0.05;
  ctx.beginPath();
  ctx.setLineDash([4, 4]);
  ctx.moveTo(0, threshY);
  ctx.lineTo(w, threshY);
  ctx.strokeStyle = 'rgba(239,68,68,0.4)';
  ctx.lineWidth = 1;
  ctx.stroke();
  ctx.setLineDash([]);
}

let simulating = false;

async function simulateRequest() {
  if (simulating) return;
  simulating = true;

  const btn = document.getElementById('btn-simulate');
  const btnText = document.getElementById('simulate-btn-text');
  const spinner = document.getElementById('btn-spinner');

  btnText.classList.add('hidden');
  spinner.classList.remove('hidden');

  // Simulate async delay
  const res = simulateNdResult();
  const delay = Math.min(res.latencyMs * 0.05, 1200); // compressed for demo
  await new Promise(r => setTimeout(r, delay));

  // Remove empty state
  const emptyEl = responsesContainer.querySelector('.demo-empty');
  if (emptyEl) emptyEl.remove();

  // Prepend response
  responsesContainer.insertAdjacentHTML('afterbegin', buildResponseItem(res));

  // Keep max 20
  while (responsesContainer.children.length > 20) {
    responsesContainer.removeChild(responsesContainer.lastChild);
  }

  // Update count
  responseCount.textContent = `${requestCount} request${requestCount !== 1 ? 's' : ''}`;

  // Track D(f) history
  dfHistory.push(res.df);

  // Update metrics
  updateMetrics();

  // Update D(f) bar in formula section
  if (dfHistory.length > 0) {
    const avg = dfHistory.reduce((a, b) => a + b, 0) / dfHistory.length;
    animateDfBar(avg);
  }

  // Trigger governance terminal if high D(f)
  if (res.df > 0.65) {
    addTerminalLine(`[Governance] 🚨 D(f)=${res.df} exceeds threshold 0.65`, 'warn');
    addTerminalLine('[Governance] Applying tighten_timeout to gateway...', 'action');
    setTimeout(() => addTerminalLine('[Governance] ✅ oracle_timeout_seconds: 12s → 3s', 'action'), 800);
    setTimeout(() => addTerminalLine('[Governance] ✅ ML forced to model.eval() mode', 'action'), 1400);
  } else {
    addTerminalLine(`[Governance] D(f)=${res.df} — within bounds (${res.ndClasses.join(', ') || 'none'})`);
  }

  btnText.classList.remove('hidden');
  spinner.classList.add('hidden');
  simulating = false;
}

function clearResults() {
  requestCount = 0;
  dfHistory.length = 0;
  responsesContainer.innerHTML = `
    <div class="demo-empty">
      <span class="empty-icon">⛓️</span>
      <span>Send a request to see non-determinism in action</span>
    </div>`;
  responseCount.textContent = '0 requests';
  ['lm-df','lm-paths','lm-outputs','lm-lost','lm-oracle'].forEach(id => {
    document.getElementById(id).textContent = '—';
  });
  animateDfBar(0);
}

/* ─── Governance Terminal ───────────────────────────────── */
const terminalBody = document.getElementById('terminal-body');
let terminalLines = 2;

function addTerminalLine(text, cls = '') {
  const line = document.createElement('div');
  line.className = `terminal-line${cls ? ' ' + cls : ''}`;
  line.textContent = text;
  terminalBody.appendChild(line);
  terminalBody.scrollTop = terminalBody.scrollHeight;
  terminalLines++;

  // Keep max 30 lines
  while (terminalBody.children.length > 30) {
    terminalBody.removeChild(terminalBody.firstChild);
  }
}

// Idle terminal messages
const idleMessages = [
  { text: '[Governance] Polling traces from OTel Collector...', cls: 'dim' },
  { text: '[Governance] Computing D(f) for request_hash group...', cls: 'dim' },
  { text: '[Governance] Traces ingested: 0', cls: 'dim' },
];

let idleIdx = 0;
setInterval(() => {
  if (requestCount === 0) {
    addTerminalLine(idleMessages[idleIdx % idleMessages.length].text, 'dim');
    idleIdx++;
  }
}, 4000);

/* ─── Paper section expand/collapse ─────────────────────── */
function toggleSection(id) {
  const full = document.getElementById(`ps-full-${id}`);
  if (!full) return;
  const isOpen = full.style.display !== 'none';
  full.style.display = isOpen ? 'none' : 'block';
}

/* ─── Keyboard shortcut: Space to send request ─────────── */
document.addEventListener('keydown', (e) => {
  if (e.code === 'Space' && e.target === document.body) {
    e.preventDefault();
    const demoSection = document.getElementById('demo');
    const rect = demoSection.getBoundingClientRect();
    if (rect.top < window.innerHeight && rect.bottom > 0) {
      simulateRequest();
    }
  }
});

/* ─── Counter animation on hero stats ──────────────────── */
function animateCounter(el, target, duration = 1200) {
  const start = performance.now();
  const from = 0;
  const update = (time) => {
    const elapsed = time - start;
    const progress = Math.min(elapsed / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = Math.round(from + (target - from) * eased);
    el.textContent = current.toLocaleString();
    if (progress < 1) requestAnimationFrame(update);
  };
  requestAnimationFrame(update);
}

const statsObs = new IntersectionObserver((entries) => {
  if (entries[0].isIntersecting) {
    const requestsStat = document.getElementById('stat-requests');
    animateCounter(requestsStat, 1000);
    statsObs.disconnect();
  }
}, { threshold: 0.5 });

const heroStats = document.querySelector('.hero-stats');
if (heroStats) statsObs.observe(heroStats);

/* ─── Tooltip on arch nodes ─────────────────────────────── */
const archNodes = document.querySelectorAll('.arch-node');
archNodes.forEach(node => {
  node.addEventListener('mouseenter', () => {
    node.style.boxShadow = '0 0 20px rgba(0,200,255,0.3)';
  });
  node.addEventListener('mouseleave', () => {
    node.style.boxShadow = '';
  });
});
