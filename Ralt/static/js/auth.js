/* ============================================================
   RaltHiring — Production JWT Authentication & UI Integration
   ============================================================ */
(function () {
  'use strict';

  var API_BASE = '/api/v1';
  var ACCESS_KEY = 'ralt_access_token';
  var REFRESH_KEY = 'ralt_refresh_token';
  var USER_KEY = 'ralt_user';
  var refreshPromise = null;

  function getAccessToken() {
    return localStorage.getItem(ACCESS_KEY) || '';
  }

  function getRefreshToken() {
    return localStorage.getItem(REFRESH_KEY) || '';
  }

  function getCurrentUser() {
    try {
      var raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function saveAuthSession(data) {
    if (!data) return;
    var access = data.access || (data.tokens && data.tokens.access) || '';
    var refresh = data.refresh || (data.tokens && data.tokens.refresh) || '';
    if (access) localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
    if (data.user) localStorage.setItem(USER_KEY, JSON.stringify(data.user));
  }

  function clearAuthSession() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function refreshAccessToken() {
    if (refreshPromise) return refreshPromise;
    var refresh = getRefreshToken();
    if (!refresh) return null;

    refreshPromise = fetch(API_BASE + '/auth/token/refresh/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: refresh })
    })
      .then(function (res) {
        return res.json().then(function (json) {
          return { ok: res.ok, json: json };
        });
      })
      .then(function (result) {
        if (result.ok && result.json && result.json.success && result.json.data) {
          if (result.json.data.access) localStorage.setItem(ACCESS_KEY, result.json.data.access);
          if (result.json.data.refresh) localStorage.setItem(REFRESH_KEY, result.json.data.refresh);
          return result.json.data.access;
        }
        clearAuthSession();
        return null;
      })
      .catch(function () {
        return null;
      })
      .finally(function () {
        refreshPromise = null;
      });

    return refreshPromise;
  }

  async function apiFetch(path, options) {
    options = options || {};
    var headers = new Headers(options.headers || {});
    var token = getAccessToken();
    if (token) headers.set('Authorization', 'Bearer ' + token);
    if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    var response = await fetch(API_BASE + path, Object.assign({}, options, { headers: headers }));
    if (response.status === 401 && getRefreshToken() && !options._retried) {
      var newToken = await refreshAccessToken();
      if (newToken) {
        headers.set('Authorization', 'Bearer ' + newToken);
        options._retried = true;
        response = await fetch(API_BASE + path, Object.assign({}, options, { headers: headers }));
      }
    }

    var json = {};
    try {
      json = await response.json();
    } catch (e) {
      json = { success: false, message: 'Unexpected server response.', errors: {} };
    }
    return { status: response.status, ok: response.ok, payload: json };
  }

  function clearFormErrors(form) {
    if (!form) return;
    form.querySelectorAll('.is-invalid').forEach(function (el) {
      el.classList.remove('is-invalid');
    });
    form.querySelectorAll('.cb-field-error').forEach(function (el) {
      el.textContent = '';
    });
    var alertBox = form.querySelector('[data-form-alert]');
    if (alertBox) {
      alertBox.classList.add('d-none');
      alertBox.textContent = '';
    }
  }

  function showFormErrors(form, payload) {
    if (!form || !payload) return;
    var errors = payload.errors || {};
    var firstStepWithError = null;

    Object.keys(errors).forEach(function (field) {
      var msgs = Array.isArray(errors[field]) ? errors[field] : [String(errors[field])];
      var input = form.querySelector('[name="' + field + '"]');
      if (input) {
        input.classList.add('is-invalid');
        var stepEl = input.closest('.reg-step');
        if (stepEl && firstStepWithError === null) {
          firstStepWithError = parseInt(stepEl.getAttribute('data-step'), 10);
        }
      }
      var errEl = form.querySelector('[data-error-for="' + field + '"]');
      if (!errEl && input && input.parentElement) {
        errEl = input.parentElement.querySelector('.cb-field-error');
      }
      if (errEl) {
        errEl.textContent = msgs[0];
      }
    });

    if (firstStepWithError !== null && window.cbShowRegStep) {
      window.cbShowRegStep(form, firstStepWithError);
    }

    var alertBox = form.querySelector('[data-form-alert]');
    if (alertBox && payload.message) {
      alertBox.textContent = payload.message;
      alertBox.classList.remove('d-none');
    }
  }

  function setLoading(btn, isLoading, loadingText) {
    if (!btn) return;
    if (isLoading) {
      btn.dataset.origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>' + (loadingText || 'Please wait...');
    } else {
      btn.disabled = false;
      if (btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
    }
  }

  function redirectByRole(user) {
    var urls = window.CB_URLS || {};
    if (!user) return;
    if (user.role === 'employer') {
      window.location.href = urls.employerDashboard || '/employer/dashboard/';
    } else if (user.role === 'admin') {
      window.location.href = '/admin/';
    } else {
      window.location.href = urls.candidateDashboard || '/candidate/dashboard/';
    }
  }

  function escapeHtml(str) {
    return String(str || '').replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function initials(name) {
    var parts = String(name || 'U').trim().split(/\s+/);
    if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    return parts[0].slice(0, 2).toUpperCase();
  }

  function renderNavbarAuthState() {
    var user = getCurrentUser();
    var token = getAccessToken();
    var desktopGuest = document.getElementById('navAuthGuestDesktop');
    var mobileGuest = document.getElementById('navAuthGuestMobile');
    var desktopUser = document.getElementById('navAuthUserDesktop');

    // If Django SSR already rendered the authenticated navbar, keep it and only sync notifications if JWT present
    if (!desktopGuest && desktopUser) {
      if (token) {
        apiFetch('/notifications/unread-count/').then(function (res) {
          if (res.ok && res.payload && res.payload.success) {
            var count = res.payload.data.unread_count || 0;
            document.querySelectorAll('.notif-badge').forEach(function (badge) {
              badge.textContent = count;
              badge.classList.toggle('d-none', count === 0);
            });
          }
        });
      }
      return;
    }

    if (!token || !user) {
      if (desktopGuest) desktopGuest.classList.remove('d-none');
      if (mobileGuest) mobileGuest.classList.remove('d-none');
      if (desktopUser) desktopUser.classList.add('d-none');
      return;
    }

    if (desktopGuest) desktopGuest.classList.add('d-none');
    if (mobileGuest) mobileGuest.classList.add('d-none');
    if (desktopUser) {
      var urls = window.CB_URLS || {};
      var dashUrl = user.role === 'employer'
        ? (urls.employerDashboard || '/employer/dashboard/')
        : (urls.candidateDashboard || '/candidate/dashboard/');
      var profUrl = user.role === 'employer'
        ? (urls.employerCompany || '/employer/company/')
        : (urls.candidateProfile || '/candidate/profile/');
      var savedUrl = urls.candidateSavedJobs || '/candidate/saved-jobs/';

      desktopUser.innerHTML =
        '<button class="user-chip" data-bs-toggle="dropdown" type="button">' +
          '<span class="avatar avatar-sm">' + escapeHtml(initials(user.full_name)) + '</span>' +
          '<span class="d-none d-sm-inline">' + escapeHtml(user.full_name || user.email) + '</span>' +
          '<i class="bi bi-chevron-down small"></i>' +
        '</button>' +
        '<ul class="dropdown-menu dropdown-menu-end cb-dropdown">' +
          '<li class="px-3 py-2 border-bottom mb-1">' +
            '<div class="fw-bold">' + escapeHtml(user.full_name || 'Member') + '</div>' +
            '<div class="small text-muted-cb">' + escapeHtml(user.email) + '</div>' +
          '</li>' +
          '<li><a class="dropdown-item" href="' + dashUrl + '"><i class="bi bi-speedometer2"></i>Dashboard</a></li>' +
          '<li><a class="dropdown-item" href="' + profUrl + '"><i class="bi bi-person"></i>Profile</a></li>' +
          (user.role === 'job_seeker'
            ? '<li><a class="dropdown-item" href="' + savedUrl + '"><i class="bi bi-bookmark"></i>Saved Jobs</a></li>'
            : '') +
          '<li><hr class="dropdown-divider"></li>' +
          '<li><a class="dropdown-item text-danger" data-action="logout" style="cursor:pointer"><i class="bi bi-box-arrow-right text-danger"></i>Logout</a></li>' +
        '</ul>';
      desktopUser.classList.remove('d-none');
    }

    // Also update dashboard topbar user info if present
    document.querySelectorAll('[data-auth-name]').forEach(function (el) {
      el.textContent = user.full_name || user.email;
    });
    document.querySelectorAll('[data-auth-email]').forEach(function (el) {
      el.textContent = user.email;
    });

    // Sync notification bell badge live
    apiFetch('/notifications/unread-count/').then(function (res) {
      if (res.ok && res.payload && res.payload.success) {
        var count = res.payload.data.unread_count || 0;
        document.querySelectorAll('.notif-badge').forEach(function (badge) {
          badge.textContent = count;
          badge.classList.toggle('d-none', count === 0);
        });
      }
    });
  }

  function getCsrfToken() {
    var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input && input.value) return input.value;
    var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  async function handleLogout() {
    var refresh = getRefreshToken();
    if (refresh && getAccessToken()) {
      try {
        await apiFetch('/auth/logout/', {
          method: 'POST',
          body: JSON.stringify({ refresh: refresh })
        });
      } catch (e) {}
    }
    clearAuthSession();
    var form = document.createElement('form');
    form.method = 'POST';
    form.action = '/logout/';
    var csrfInput = document.createElement('input');
    csrfInput.type = 'hidden';
    csrfInput.name = 'csrfmiddlewaretoken';
    csrfInput.value = getCsrfToken();
    form.appendChild(csrfInput);
    document.body.appendChild(form);
    form.submit();
  }

  function bindAuthForms() {
    // Clear field error while typing
    document.addEventListener('input', function (e) {
      var input = e.target;
      if (!input || !input.name) return;
      input.classList.remove('is-invalid');
      var form = input.closest('form');
      if (form) {
        var errEl = form.querySelector('[data-error-for="' + input.name + '"]');
        if (errEl) errEl.textContent = '';
      }
    });

    // Live email availability check on signup forms
    document.querySelectorAll('form[data-form="register-candidate"] input[name="email"], form[data-form="register-employer"] input[name="email"]').forEach(function (emailInput) {
      emailInput.addEventListener('blur', async function () {
        var val = emailInput.value.trim();
        var hint = emailInput.closest('.col-12, .col-sm-6, .mb-3')?.querySelector('[data-email-hint]');
        if (!val || !hint) return;
        var res = await apiFetch('/auth/check-email/?email=' + encodeURIComponent(val));
        if (res.ok && res.payload && res.payload.data) {
          hint.textContent = res.payload.message;
          hint.className = 'cb-email-hint ' + (res.payload.data.available ? 'ok' : 'bad');
        }
      });
    });

    // Logout click delegation (JS buttons + CSRF POST forms)
    document.addEventListener('click', function (e) {
      var logoutBtn = e.target.closest('[data-action="logout"]');
      if (logoutBtn) {
        e.preventDefault();
        handleLogout();
      }
    });
    document.addEventListener('submit', function (e) {
      var form = e.target;
      if (form && form.querySelector('[data-action="logout-form"]')) {
        var refresh = getRefreshToken();
        var access = getAccessToken();
        if (refresh && access) {
          try {
            fetch(API_BASE + '/auth/logout/', {
              method: 'POST',
              keepalive: true,
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + access
              },
              body: JSON.stringify({ refresh: refresh })
            });
          } catch (err) {}
        }
        clearAuthSession();
      }
    });

    // Login submit
    var loginForm = document.querySelector('form[data-form="login"]');
    if (loginForm) {
      loginForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        clearFormErrors(loginForm);
        var btn = loginForm.querySelector('button[type="submit"], button:not([type])');
        var activeRoleBtn = document.querySelector('[data-action="login-role"].active');
        var roleAttr = activeRoleBtn ? activeRoleBtn.getAttribute('data-role') : 'candidate';
        var role = roleAttr === 'employer' ? 'employer' : 'job_seeker';
        var rememberEl = loginForm.querySelector('[name="remember_me"]');

        setLoading(btn, true, 'Signing in...');
        var res = await apiFetch('/auth/login/', {
          method: 'POST',
          body: JSON.stringify({
            identifier: (loginForm.querySelector('[name="identifier"], [name="email"]').value || '').trim(),
            password: loginForm.querySelector('[name="password"]').value,
            remember_me: !!(rememberEl && rememberEl.checked),
            role: role
          })
        });
        setLoading(btn, false);

        if (res.ok && res.payload && res.payload.success) {
          saveAuthSession(res.payload.data);
          if (window.cbToast) window.cbToast('Welcome back!', 'success');
          setTimeout(function () {
            redirectByRole(res.payload.data.user);
          }, 350);
        } else {
          showFormErrors(loginForm, res.payload);
          if (window.cbToast) window.cbToast(res.payload.message || 'Login failed.', 'danger');
        }
      });
    }

    // Candidate Registration submit
    var candForm = document.querySelector('form[data-form="register-candidate"]');
    if (candForm) {
      candForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        clearFormErrors(candForm);
        var btn = candForm.querySelector('button[type="submit"]');
        var fullNameEl = candForm.querySelector('[name="full_name"]');
        var fullName = fullNameEl
          ? fullNameEl.value.trim()
          : ((candForm.querySelector('[name="fname"]')?.value || '') + ' ' + (candForm.querySelector('[name="lname"]')?.value || '')).trim();
        var expSelect = candForm.querySelector('[name="experience_level"], [name="exp"]');
        var expVal = expSelect ? expSelect.value.toLowerCase() : 'fresher';
        var experienceLevel = expVal.indexOf('fresher') !== -1 ? 'fresher' : 'experienced';
        var termsEl = candForm.querySelector('[name="terms_accepted"]');

        setLoading(btn, true, 'Creating account...');
        var res = await apiFetch('/auth/register/', {
          method: 'POST',
          body: JSON.stringify({
            full_name: fullName,
            email: (candForm.querySelector('[name="email"]').value || '').trim(),
            mobile: (candForm.querySelector('[name="mobile"], [name="phone"]').value || '').trim(),
            password: candForm.querySelector('[name="password"]').value,
            confirm_password: candForm.querySelector('[name="confirm_password"]').value,
            role: 'job_seeker',
            experience_level: experienceLevel,
            headline: (candForm.querySelector('[name="headline"]')?.value || '').trim(),
            location: (candForm.querySelector('[name="location"]')?.value || '').trim(),
            terms_accepted: !!(termsEl && termsEl.checked)
          })
        });
        setLoading(btn, false);

        if (res.ok && res.payload && res.payload.success) {
          saveAuthSession(res.payload.data);
          if (window.cbToast) window.cbToast(res.payload.message || 'Account created!', 'success');
          setTimeout(function () {
            redirectByRole(res.payload.data.user);
          }, 500);
        } else {
          showFormErrors(candForm, res.payload);
          if (window.cbToast) window.cbToast(res.payload.message || 'Please fix the highlighted errors.', 'danger');
        }
      });
    }

    // Employer Registration submit
    var empForm = document.querySelector('form[data-form="register-employer"]');
    if (empForm) {
      empForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        clearFormErrors(empForm);
        var btn = empForm.querySelector('button[type="submit"], button:not([type])');
        var termsEl = empForm.querySelector('[name="terms_accepted"]');

        setLoading(btn, true, 'Creating employer account...');
        var res = await apiFetch('/auth/register/', {
          method: 'POST',
          body: JSON.stringify({
            full_name: (empForm.querySelector('[name="full_name"], [name="name"]').value || '').trim(),
            email: (empForm.querySelector('[name="email"]').value || '').trim(),
            mobile: (empForm.querySelector('[name="mobile"]').value || '').trim(),
            password: empForm.querySelector('[name="password"]').value,
            confirm_password: empForm.querySelector('[name="confirm_password"]').value,
            role: 'employer',
            company_name: (empForm.querySelector('[name="company_name"], [name="company"]').value || '').trim(),
            designation: (empForm.querySelector('[name="designation"]').value || '').trim(),
            terms_accepted: !!(termsEl && termsEl.checked)
          })
        });
        setLoading(btn, false);

        if (res.ok && res.payload && res.payload.success) {
          saveAuthSession(res.payload.data);
          if (window.cbToast) window.cbToast(res.payload.message || 'Employer account created!', 'success');
          setTimeout(function () {
            redirectByRole(res.payload.data.user);
          }, 500);
        } else {
          showFormErrors(empForm, res.payload);
          if (window.cbToast) window.cbToast(res.payload.message || 'Registration failed.', 'danger');
        }
      });
    }

    // Forgot Password submit
    var forgotForm = document.querySelector('form[data-form="forgot"]');
    if (forgotForm) {
      forgotForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        clearFormErrors(forgotForm);
        var btn = forgotForm.querySelector('button[type="submit"], button:not([type])');
        setLoading(btn, true, 'Sending...');
        var res = await apiFetch('/auth/forgot-password/', {
          method: 'POST',
          body: JSON.stringify({
            email: (forgotForm.querySelector('[name="email"]').value || '').trim()
          })
        });
        setLoading(btn, false);
        if (res.ok && res.payload && res.payload.success) {
          if (window.cbToast) window.cbToast(res.payload.message, 'success');
          forgotForm.reset();
        } else {
          showFormErrors(forgotForm, res.payload);
          if (window.cbToast) window.cbToast(res.payload.message || 'Request failed.', 'danger');
        }
      });
    }

    // Reset Password submit
    var resetForm = document.querySelector('form[data-form="reset"]');
    if (resetForm) {
      var tokenParam = new URLSearchParams(window.location.search).get('token') || '';
      var tokenField = resetForm.querySelector('[name="token"]');
      if (tokenField && tokenParam && !tokenField.value) {
        tokenField.value = tokenParam;
      }
      resetForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        clearFormErrors(resetForm);
        var btn = resetForm.querySelector('button[type="submit"], button:not([type])');
        setLoading(btn, true, 'Updating...');
        var res = await apiFetch('/auth/reset-password/', {
          method: 'POST',
          body: JSON.stringify({
            token: (resetForm.querySelector('[name="token"]')?.value || tokenParam).trim(),
            new_password: resetForm.querySelector('[name="new_password"], [name="password"]').value,
            confirm_password: resetForm.querySelector('[name="confirm_password"], [name="confirm"]').value
          })
        });
        setLoading(btn, false);
        if (res.ok && res.payload && res.payload.success) {
          if (window.cbToast) window.cbToast(res.payload.message, 'success');
          setTimeout(function () {
            window.location.href = (window.CB_URLS && window.CB_URLS.login) || '/login/';
          }, 700);
        } else {
          showFormErrors(resetForm, res.payload);
          if (window.cbToast) window.cbToast(res.payload.message || 'Reset failed.', 'danger');
        }
      });
    }
  }

  window.RaltAuth = {
    apiFetch: apiFetch,
    getAccessToken: getAccessToken,
    getCurrentUser: getCurrentUser,
    saveAuthSession: saveAuthSession,
    clearAuthSession: clearAuthSession,
    logout: handleLogout,
    renderNavbarAuthState: renderNavbarAuthState
  };

  document.addEventListener('DOMContentLoaded', function () {
    renderNavbarAuthState();
    bindAuthForms();
  });
})();
