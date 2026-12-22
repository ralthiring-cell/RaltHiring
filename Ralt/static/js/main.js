/* ============================================================
   RaltHiring — shared interactions for the static templates
   Lightweight demo behaviour: modals, toasts, form feedback,
   password toggles, steppers, tabs and dashboard charts.
   ============================================================ */
(function () {
  'use strict';

  function toast(msg, type) {
    var box = document.getElementById('toastBox');
    if (!box || !window.bootstrap) return;
    var icons = {
      success: 'bi-check-circle-fill text-success',
      danger: 'bi-exclamation-triangle-fill text-danger',
      info: 'bi-info-circle-fill text-cb'
    };
    var el = document.createElement('div');
    el.className = 'toast toast-cb bg-white';
    el.innerHTML = '<div class="toast-body"><i class="bi ' + (icons[type] || icons.success) + ' fs-5"></i><span>' + msg + '</span><button type="button" class="btn-close ms-auto" data-bs-dismiss="toast"></button></div>';
    box.appendChild(el);
    var t = new bootstrap.Toast(el, { delay: 3400 });
    t.show();
    el.addEventListener('hidden.bs.toast', function () { el.remove(); });
  }
  window.cbToast = toast;

  function showStep(form, n) {
    var steps = form.querySelectorAll('.reg-step');
    var total = steps.length;
    steps.forEach(function (s) {
      s.classList.toggle('d-none', parseInt(s.getAttribute('data-step'), 10) !== n);
    });
    var stepper = form.parentElement.querySelector('.stepper');
    if (stepper) {
      stepper.querySelectorAll('.step-dot').forEach(function (d, i) {
        d.classList.toggle('active', i + 1 === n);
        d.classList.toggle('done', i + 1 < n);
      });
    }
    var prevBtn = form.querySelector('[data-action="reg-prev"]');
    var nextBtn = form.querySelector('[data-action="reg-next"]');
    var submitBtn = form.querySelector('[data-action="reg-submit"], button[type="submit"]');
    if (prevBtn) prevBtn.classList.toggle('d-none', n <= 1);
    if (nextBtn) nextBtn.classList.toggle('d-none', n >= total);
    if (submitBtn) submitBtn.classList.toggle('d-none', n < total);
  }
  window.cbShowRegStep = showStep;

  document.addEventListener('DOMContentLoaded', function () {
    // Close the mobile navbar after choosing a link
    document.querySelectorAll('#mainNav a.nav-link, #mainNav .dropdown-item').forEach(function (a) {
      a.addEventListener('click', function () {
        var nav = document.querySelector('.navbar-collapse.show');
        if (nav) nav.classList.remove('show');
      });
    });

    // Seed the apply modal from the clicked job
    var applyModalEl = document.getElementById('applyModal');
    document.addEventListener('click', function (e) {
      var applyBtn = e.target.closest('[data-action="apply"]');
      if (applyBtn) {
        e.preventDefault();
        if (!applyModalEl || !window.bootstrap) return;
        var title = applyBtn.getAttribute('data-title') || 'this position';
        var id = applyBtn.getAttribute('data-id') || '';
        var t = document.getElementById('applyJobTitle');
        var m = document.getElementById('applyJobMeta');
        var i = document.getElementById('applyJobId');
        if (t) t.textContent = title;
        if (m) m.textContent = 'RaltHiring demo application';
        if (i) i.value = id;
        new bootstrap.Modal(applyModalEl).show();
        return;
      }

      var pw = e.target.closest('[data-action="toggle-pw"]');
      if (pw) {
        var inp = pw.parentElement.querySelector('input');
        if (inp) {
          inp.type = inp.type === 'password' ? 'text' : 'password';
          pw.innerHTML = '<i class="bi bi-eye' + (inp.type === 'text' ? '-slash' : '') + '"></i>';
        }
        return;
      }

      var role = e.target.closest('[data-action="login-role"]');
      if (role) {
        document.querySelectorAll('[data-action="login-role"]').forEach(function (b) { b.classList.remove('active'); });
        role.classList.add('active');
        var roleVal = role.getAttribute('data-role') === 'employer' ? 'employer' : 'candidate';
        var label = document.querySelector('[data-role-label]');
        if (label) label.textContent = roleVal === 'employer' ? 'Employer' : 'Candidate';
        var roleInput = document.getElementById('loginRoleInput');
        if (roleInput) roleInput.value = roleVal;
        return;
      }

      var social = e.target.closest('[data-action="social-login"]');
      if (social) {
        var provider = social.getAttribute('data-provider') || social.textContent.trim() || 'Social';
        toast(provider + ' sign-in is a demo. Connect your OAuth provider to enable it.', 'info');
        return;
      }

      var tab = e.target.closest('[data-action="app-tab"],[data-action="notif-tab"],[data-action="emp-job-status"],[data-action="faq-cat"],[data-action="trend-tab"],[data-action="price-period"]');
      if (tab) {
        var wrap = tab.parentElement && tab.parentElement.parentElement;
        if (wrap) wrap.querySelectorAll('.active').forEach(function (x) { x.classList.remove('active'); });
        tab.classList.add('active');
        return;
      }

      var next = e.target.closest('[data-action="reg-next"]');
      if (next) {
        var form = next.closest('form');
        var step = form.querySelector('.reg-step:not(.d-none)');
        if (!step) return;
        var ok = true;
        step.querySelectorAll('[required]').forEach(function (r) {
          if (!r.checkValidity()) { r.reportValidity(); ok = false; }
        });
        if (ok) showStep(form, parseInt(step.getAttribute('data-step'), 10) + 1);
        return;
      }

      var prev = e.target.closest('[data-action="reg-prev"]');
      if (prev) {
        var form2 = prev.closest('form');
        var step2 = form2.querySelector('.reg-step:not(.d-none)');
        if (step2) showStep(form2, parseInt(step2.getAttribute('data-step'), 10) - 1);
      }
    });

    // Demo form handling (auth forms are handled by auth.js)
    document.addEventListener('submit', function (e) {
      var f = e.target.closest('form[data-form]');
      if (!f) return;
      var kind = f.getAttribute('data-form');
      if (
        kind === 'login' ||
        kind === 'register-candidate' ||
        kind === 'register-employer' ||
        kind === 'forgot' ||
        kind === 'reset'
      ) {
        return;
      }
      e.preventDefault();
      if (kind === 'hero-search' || kind === 'advanced-search') {
        window.location.href = (window.CB_URLS && window.CB_URLS.jobs) || 'jobs.html';
        return;
      }
      var msg = 'Demo: your submission was received.';
      if (kind === 'newsletter') msg = 'Subscribed! Check your inbox for this week’s digest.';
      if (kind === 'contact') msg = 'Thanks for reaching out! We’ll reply within 4 hours.';
      if (kind === 'apply') {
        msg = 'Application submitted successfully!';
        if (applyModalEl && bootstrap.Modal.getInstance(applyModalEl)) bootstrap.Modal.getInstance(applyModalEl).hide();
      }
      toast(msg);
      if (kind === 'newsletter' || kind === 'contact') f.reset();
    });

    // Password strength meter
    var np = document.getElementById('newPw');
    if (np) {
      np.addEventListener('input', function () {
        var v = np.value, s = 0;
        if (v.length >= 8) s++;
        if (/[A-Z]/.test(v)) s++;
        if (/[0-9]/.test(v)) s++;
        if (/[^A-Za-z0-9]/.test(v)) s++;
        var cols = ['#e5484d', '#f6a723', '#1a6bf0', '#1f9d57'];
        var bar = document.getElementById('pwBar');
        if (bar) { bar.style.width = (s * 25) + '%'; bar.style.background = cols[Math.max(0, s - 1)]; }
        var tx = document.getElementById('pwText');
        if (tx) tx.textContent = ['Too weak', 'Weak', 'Fair', 'Good', 'Strong password'][s];
      });
    }

    if (window.bootstrap && window.bootstrap.Tooltip) {
      document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
        new window.bootstrap.Tooltip(el);
      });
    }

    initCharts();
  });

  function readJsonScript(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    try {
      return JSON.parse(el.textContent || 'null');
    } catch (e) {
      return null;
    }
  }

  function initCharts() {
    if (!window.Chart) return;
    var grid = { color: '#eef2f8' };
    var appChart = document.getElementById('appChart');
    if (appChart && !appChart.dataset.ready) {
      appChart.dataset.ready = '1';
      new Chart(appChart, {
        type: 'line',
        data: {
          labels: ['Dec', 'Jan', 'Feb', 'Mar', 'Apr', 'May'],
          datasets: [
            { label: 'Applications', data: [3, 5, 4, 8, 6, 10], borderColor: '#1a6bf0', backgroundColor: 'rgba(26,107,240,.12)', fill: true, tension: .4, borderWidth: 3, pointRadius: 4, pointBackgroundColor: '#fff', pointBorderWidth: 2.5 },
            { label: 'Interviews', data: [1, 2, 1, 3, 2, 4], borderColor: '#f6a723', backgroundColor: 'transparent', tension: .4, borderWidth: 2.5, borderDash: [5, 5], pointRadius: 3 }
          ]
        },
        options: { plugins: { legend: { position: 'bottom' } }, scales: { y: { grid: grid, beginAtZero: true }, x: { grid: { display: false } } } }
      });
    }
    var statusChart = document.getElementById('statusChart');
    if (statusChart && !statusChart.dataset.ready) {
      statusChart.dataset.ready = '1';
      new Chart(statusChart, {
        type: 'doughnut',
        data: { labels: ['Applied', 'Shortlisted', 'Interview', 'Rejected'], datasets: [{ data: [6, 3, 2, 1], backgroundColor: ['#1a6bf0', '#1f9d57', '#7c3aed', '#e5484d'], borderWidth: 0 }] },
        options: { plugins: { legend: { position: 'bottom' } }, cutout: '66%' }
      });
    }
    var empBar = document.getElementById('empBarChart');
    var empBarData = readJsonScript('emp-bar-data');
    if (empBar && !empBar.dataset.ready && empBarData && Array.isArray(empBarData.labels) && empBarData.labels.length) {
      empBar.dataset.ready = '1';
      new Chart(empBar, {
        type: 'bar',
        data: {
          labels: empBarData.labels,
          datasets: [{ label: 'Applicants', data: empBarData.counts || [], backgroundColor: '#1a6bf0', borderRadius: 8, barThickness: 34 }]
        },
        options: { plugins: { legend: { display: false } }, scales: { y: { grid: grid, beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } } }
      });
    }
    var empFunnel = document.getElementById('empFunnel');
    var empFunnelData = readJsonScript('emp-funnel-data');
    if (empFunnel && !empFunnel.dataset.ready && empFunnelData && Array.isArray(empFunnelData.counts)) {
      empFunnel.dataset.ready = '1';
      new Chart(empFunnel, {
        type: 'doughnut',
        data: {
          labels: empFunnelData.labels || ['Applied', 'Shortlisted', 'Interview', 'Hired', 'Rejected'],
          datasets: [{ data: empFunnelData.counts, backgroundColor: ['#1a6bf0', '#1f9d57', '#7c3aed', '#0e8a80', '#e5484d'], borderWidth: 0 }]
        },
        options: { plugins: { legend: { position: 'bottom' } }, cutout: '62%' }
      });
    }
  }
})();
