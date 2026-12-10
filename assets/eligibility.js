/**
 * FreeJobDekho.in Shared Eligibility Matcher, Live Countdown & Application Tracker
 * Shared by homepage (index.html) and all static /job/* pages via localStorage.
 */
(function (global) {
  'use strict';

  var PROFILE_KEY = 'fjd_aspirant_profile';
  var SAVED_KEY = 'fjd_saved_jobs';
  var APPLIED_KEY = 'fjd_applied_jobs';

  var CAT_RELAXATION = {
    GEN: 0,
    EWS: 0,
    OBC: 3,
    SC: 5,
    ST: 5,
    PWBD: 10
  };

  var QUAL_RANK = {
    '10th Pass': 1,
    '12th Pass': 2,
    'ITI / Diploma': 2.5,
    'Graduate': 3,
    'B.Ed / D.El.Ed': 3.5,
    'Post Graduate': 4
  };

  function readJson(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function writeJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (e) { /* storage unavailable */ }
  }

  function getProfile() {
    var p = readJson(PROFILE_KEY, null);
    return p && typeof p === 'object' ? p : null;
  }

  function saveProfile(profile) {
    writeJson(PROFILE_KEY, profile);
  }

  function clearProfile() {
    try { localStorage.removeItem(PROFILE_KEY); } catch (e) { /* ignore */ }
  }

  function getSavedIds() {
    var arr = readJson(SAVED_KEY, []);
    return Array.isArray(arr) ? arr : [];
  }

  function getAppliedIds() {
    var arr = readJson(APPLIED_KEY, []);
    return Array.isArray(arr) ? arr : [];
  }

  function toggleListId(key, id) {
    var arr = readJson(key, []);
    if (!Array.isArray(arr)) arr = [];
    var idx = arr.indexOf(id);
    var active = false;
    if (idx > -1) {
      arr.splice(idx, 1);
    } else {
      arr.push(id);
      active = true;
    }
    writeJson(key, arr);
    return active;
  }

  function parseDmyDate(raw) {
    if (!raw || typeof raw !== 'string') return null;
    var m = raw.match(/(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})/);
    if (!m) return null;
    var d = parseInt(m[1], 10);
    var mon = parseInt(m[2], 10) - 1;
    var y = parseInt(m[3], 10);
    if (y < 100) y += 2000;
    var dt = new Date(y, mon, d);
    return isNaN(dt.getTime()) ? null : dt;
  }

  function getDaysRemaining(lastDateStr) {
    var dt = parseDmyDate(lastDateStr);
    if (!dt) return null;
    var today = new Date();
    today.setHours(0, 0, 0, 0);
    return Math.ceil((dt - today) / 86400000);
  }

  function calcExactAgeYears(dobStr) {
    if (!dobStr) return null;
    var s = String(dobStr).trim();
    var iso = s;
    var dmy = s.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
    if (dmy) {
      iso = dmy[3] + '-' + ('0' + dmy[2]).slice(-2) + '-' + ('0' + dmy[1]).slice(-2);
    }
    var dob = new Date(iso + 'T00:00:00');
    if (isNaN(dob.getTime())) return null;
    var now = new Date();
    var years = (now - dob) / (365.2425 * 86400000);
    return years >= 10 && years <= 80 ? years : null;
  }

  function parseAgeBounds(ageText) {
    var txt = String(ageText || '');
    var range = txt.match(/(\d{2})\s*(?:to|-|–)\s*(\d{2})/i);
    if (range) {
      return { min: parseInt(range[1], 10), max: parseInt(range[2], 10) };
    }
    var maxOnly = txt.match(/(?:max(?:imum)?|upto|up to|not exceeding|below)\s*(\d{2})/i);
    if (maxOnly) {
      return { min: 18, max: parseInt(maxOnly[1], 10) };
    }
    var minOnly = txt.match(/(?:min(?:imum)?)\s*(\d{2})/i);
    if (minOnly) {
      return { min: parseInt(minOnly[1], 10), max: 45 };
    }
    return { min: 18, max: 35 };
  }

  function normalizeQualRank(rawQual, detail) {
    var hay = (String(rawQual || '') + ' ' + String(detail || '')).toLowerCase();
    if (/\bb\.?ed\b|\bd\.?el\.?ed\b|teaching|ctet|tet\b/.test(hay)) return QUAL_RANK['B.Ed / D.El.Ed'];
    if (/post grad|master|\bm\.?tech\b|\bm\.?sc\b|\bmba\b|\bmca\b|\bm\.?a\b|\bm\.?com\b|md\b|ms\b|phd/.test(hay)) return QUAL_RANK['Post Graduate'];
    if (/graduate|degree|\bb\.?tech\b|\bb\.?e\b|\bb\.?sc\b|\bb\.?com\b|\bb\.?a\b|mbbs|llb/.test(hay)) return QUAL_RANK['Graduate'];
    if (/iti|diploma|polytechnic/.test(hay)) return QUAL_RANK['ITI / Diploma'];
    if (/12th|10\+2|intermediate|hsc/.test(hay)) return QUAL_RANK['12th Pass'];
    if (/10th|matric|sslc|8th/.test(hay)) return QUAL_RANK['10th Pass'];
    return 1;
  }

  function evaluateJob(job, profile) {
    if (!profile || !profile.dob) {
      return { checked: false, eligible: null, statusLabel: '', reason: '' };
    }
    var ageYears = calcExactAgeYears(profile.dob);
    if (ageYears === null) {
      return { checked: false, eligible: null, statusLabel: '', reason: '' };
    }
    var cat = profile.category || 'GEN';
    var relax = CAT_RELAXATION[cat] || 0;
    var bounds = parseAgeBounds(job.ageLimit);
    var effectiveMax = bounds.max + relax;
    var ageOk = ageYears >= bounds.min && ageYears <= effectiveMax;

    var userQualKey = profile.qual || 'Graduate';
    var userRank = QUAL_RANK[userQualKey] || 3;
    var reqRank = normalizeQualRank(job.qualification, job.qualificationDetail);
    var qualOk = true;
    if (reqRank === QUAL_RANK['ITI / Diploma']) {
      qualOk = userQualKey === 'ITI / Diploma' || userRank >= 3;
    } else if (reqRank === QUAL_RANK['B.Ed / D.El.Ed']) {
      qualOk = userQualKey === 'B.Ed / D.El.Ed' || userRank >= 4;
    } else {
      qualOk = userRank >= reqRank;
    }

    var ageStr = ageYears.toFixed(1);
    var relaxNote = relax > 0 ? ' (' + cat + ' +' + relax + 'y relaxation → max ' + effectiveMax + 'y)' : ' (Limit: ' + bounds.min + '–' + bounds.max + 'y)';
    if (ageOk && qualOk) {
      return {
        checked: true,
        eligible: true,
        statusLabel: '✅ Eligible',
        reason: 'Your age ' + ageStr + ' yrs fits' + relaxNote + ' & ' + userQualKey + ' meets ' + (job.qualification || 'required criteria') + '.',
        userAgeYears: ageYears,
        effectiveMaxAge: effectiveMax
      };
    }

    var reasons = [];
    if (ageYears < bounds.min) {
      reasons.push('Minimum age is ' + bounds.min + ' yrs (yours: ' + ageStr + ' yrs)');
    } else if (ageYears > effectiveMax) {
      reasons.push('Age ' + ageStr + ' yrs exceeds ' + effectiveMax + ' yrs limit' + (relax > 0 ? ' incl. ' + cat + ' +' + relax + 'y' : ''));
    }
    if (!qualOk) {
      reasons.push('Requires ' + (job.qualification || 'higher qualification') + ' (profile: ' + userQualKey + ')');
    }
    return {
      checked: true,
      eligible: false,
      statusLabel: '⚠️ Check Criteria',
      reason: reasons.join(' • '),
      userAgeYears: ageYears,
      effectiveMaxAge: effectiveMax
    };
  }

  function escapeHtml(s) {
    return String(s || '').replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function mountStaticJobWidget(el) {
    var job = {
      id: el.getAttribute('data-job-id') || '',
      title: el.getAttribute('data-job-title') || 'Govt Job',
      ageLimit: el.getAttribute('data-job-age') || '18 to 35 Years',
      qualification: el.getAttribute('data-job-qual') || 'Graduate',
      qualificationDetail: el.getAttribute('data-job-qualdetail') || '',
      lastDate: el.getAttribute('data-job-lastdate') || '',
      category: el.getAttribute('data-job-cat') || 'latest-jobs',
      isExpired: el.getAttribute('data-job-expired') === '1'
    };

    function render() {
      var profile = getProfile() || { dob: '', category: 'GEN', qual: 'Graduate' };
      var saved = getSavedIds().indexOf(job.id) > -1;
      var applied = getAppliedIds().indexOf(job.id) > -1;
      var dLeft = !job.isExpired && job.category === 'latest-jobs' ? getDaysRemaining(job.lastDate) : null;

      var countdownHtml = '';
      if (job.isExpired || (dLeft !== null && dLeft < 0)) {
        countdownHtml = '<span style="background:#fee2e2;color:#b91c1c;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:800;">🔒 Application Closed</span>';
      } else if (dLeft === 0) {
        countdownHtml = '<span style="background:#ffedd5;color:#c2410c;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:800;">🔥 Last Day Today!</span>';
      } else if (dLeft !== null && dLeft <= 5) {
        countdownHtml = '<span style="background:#ffedd5;color:#c2410c;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:800;">⏳ Only ' + dLeft + ' Day' + (dLeft === 1 ? '' : 's') + ' Left</span>';
      } else if (dLeft !== null) {
        countdownHtml = '<span style="background:#dcfce7;color:#15803d;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:800;">📅 ' + dLeft + ' Days Remaining</span>';
      }

      var res = evaluateJob(job, profile);
      var resultBanner = '';
      if (res.checked) {
        var bg = res.eligible ? '#dcfce7' : '#fef3c7';
        var bd = res.eligible ? '#86efac' : '#fde68a';
        var fg = res.eligible ? '#166534' : '#92400e';
        resultBanner =
          '<div style="margin-top:10px;padding:10px 12px;border-radius:8px;background:' + bg + ';border:1px solid ' + bd + ';color:' + fg + ';font-size:13px;font-weight:700;line-height:1.45;">' +
            escapeHtml(res.statusLabel + ': ' + res.reason) +
          '</div>';
      }

      var waInvite = 'https://api.whatsapp.com/send?text=' + encodeURIComponent(
        '🎯 Check in 1 click if you are eligible (DOB + Category) for ' + job.title + ':\nhttps://freejobdekho.in/job/' + encodeURIComponent(job.id)
      );

      el.innerHTML =
        '<div style="margin:16px 0;padding:14px 16px;border-radius:12px;border:1.5px solid rgba(30,64,175,0.28);background:linear-gradient(135deg,rgba(30,64,175,0.05),rgba(124,58,237,0.06));">' +
          '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:10px;">' +
            '<div style="font-size:14px;font-weight:800;color:var(--text);">🎯 1-Click Eligibility &amp; Application Tracker</div>' +
            countdownHtml +
          '</div>' +
          '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;align-items:end;">' +
            '<div><label style="display:block;font-size:11px;font-weight:700;color:var(--text-muted);margin-bottom:3px;">Date of Birth</label>' +
            '<input type="date" id="fjdStaticDob" value="' + escapeHtml(profile.dob || '') + '" style="width:100%;padding:7px 9px;border:1px solid var(--border);border-radius:7px;background:var(--surface);color:var(--text);font-size:12.5px;"></div>' +
            '<div><label style="display:block;font-size:11px;font-weight:700;color:var(--text-muted);margin-bottom:3px;">Category</label>' +
            '<select id="fjdStaticCat" style="width:100%;padding:7px 9px;border:1px solid var(--border);border-radius:7px;background:var(--surface);color:var(--text);font-size:12.5px;">' +
              '<option value="GEN"' + (profile.category === 'GEN' ? ' selected' : '') + '>General / EWS (+0y)</option>' +
              '<option value="OBC"' + (profile.category === 'OBC' ? ' selected' : '') + '>OBC-NCL (+3 yrs)</option>' +
              '<option value="SC"' + (profile.category === 'SC' ? ' selected' : '') + '>SC (+5 yrs)</option>' +
              '<option value="ST"' + (profile.category === 'ST' ? ' selected' : '') + '>ST (+5 yrs)</option>' +
              '<option value="PWBD"' + (profile.category === 'PWBD' ? ' selected' : '') + '>PwBD (+10 yrs)</option>' +
            '</select></div>' +
            '<div><label style="display:block;font-size:11px;font-weight:700;color:var(--text-muted);margin-bottom:3px;">Qualification</label>' +
            '<select id="fjdStaticQual" style="width:100%;padding:7px 9px;border:1px solid var(--border);border-radius:7px;background:var(--surface);color:var(--text);font-size:12.5px;">' +
              ['10th Pass', '12th Pass', 'ITI / Diploma', 'Graduate', 'B.Ed / D.El.Ed', 'Post Graduate'].map(function (q) {
                return '<option value="' + q + '"' + ((profile.qual || 'Graduate') === q ? ' selected' : '') + '>' + q + '</option>';
              }).join('') +
            '</select></div>' +
            '<div style="display:flex;gap:6px;align-items:stretch;">' +
              '<button type="button" id="fjdStaticCheckBtn" style="flex:1;padding:8px 10px;border:none;border-radius:7px;background:#1e40af;color:#fff;font-size:12.5px;font-weight:800;cursor:pointer;">Check Eligibility</button>' +
              '<button type="button" id="fjdStaticClearBtn" title="Clear Eligibility Filter" style="padding:8px 10px;border:1px solid var(--border);border-radius:7px;background:var(--surface);color:var(--text-muted);font-size:12px;font-weight:700;cursor:pointer;">Clear</button>' +
            '</div>' +
          '</div>' +
          resultBanner +
          '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center;">' +
            '<button type="button" id="fjdStaticSaveBtn" style="padding:6px 11px;border-radius:999px;border:1px solid var(--border);background:' + (saved ? '#fef3c7' : 'var(--surface)') + ';color:var(--text);font-size:12px;font-weight:700;cursor:pointer;">' + (saved ? '⭐ Saved' : '☆ Save Job') + '</button>' +
            '<button type="button" id="fjdStaticApplyBtn" style="padding:6px 11px;border-radius:999px;border:1px solid ' + (applied ? '#16a34a' : 'var(--border)') + ';background:' + (applied ? '#dcfce7' : 'var(--surface)') + ';color:' + (applied ? '#166534' : 'var(--text)') + ';font-size:12px;font-weight:700;cursor:pointer;">' + (applied ? '✅ Marked Applied' : '☑️ Mark as Applied') + '</button>' +
            '<a href="' + waInvite + '" target="_blank" rel="noopener" style="padding:6px 11px;border-radius:999px;background:#25d366;color:#fff;font-size:12px;font-weight:800;text-decoration:none;">📲 Let Friend Check Eligibility</a>' +
          '</div>' +
        '</div>';

      function saveAndRenderStatic(requireDob) {
        var dobEl = document.getElementById('fjdStaticDob');
        var dob = ((dobEl || {}).value || '').trim();
        if (!dob) {
          if (requireDob && dobEl) {
            dobEl.style.borderColor = '#dc2626';
            dobEl.focus();
          }
          return;
        }
        if (dobEl) dobEl.style.borderColor = '';
        saveProfile({
          dob: dob,
          category: (document.getElementById('fjdStaticCat') || {}).value || 'GEN',
          qual: (document.getElementById('fjdStaticQual') || {}).value || 'Graduate'
        });
        render();
      }

      var checkBtn = document.getElementById('fjdStaticCheckBtn');
      if (checkBtn) {
        checkBtn.onclick = function () { saveAndRenderStatic(true); };
      }
      var dobInput = document.getElementById('fjdStaticDob');
      var catSel = document.getElementById('fjdStaticCat');
      var qualSel = document.getElementById('fjdStaticQual');
      [dobInput, catSel, qualSel].forEach(function (inp) {
        if (inp) inp.onchange = function () { saveAndRenderStatic(false); };
      });
      var clearBtn = document.getElementById('fjdStaticClearBtn');
      if (clearBtn) {
        clearBtn.onclick = function () {
          clearProfile();
          render();
        };
      }
      var saveBtn = document.getElementById('fjdStaticSaveBtn');
      if (saveBtn) {
        saveBtn.onclick = function () {
          toggleListId(SAVED_KEY, job.id);
          render();
        };
      }
      var applyBtn = document.getElementById('fjdStaticApplyBtn');
      if (applyBtn) {
        applyBtn.onclick = function () {
          toggleListId(APPLIED_KEY, job.id);
          render();
        };
      }
    }

    render();
  }

  function mountHubCards(profile) {
    if (!profile || !profile.dob) return;
    var cards = document.querySelectorAll('.hub-card[data-hub-age]');
    for (var i = 0; i < cards.length; i++) {
      var c = cards[i];
      if (c.getAttribute('data-hub-expired') === '1' || c.getAttribute('data-hub-cat') !== 'latest-jobs') continue;
      var res = evaluateJob({
        ageLimit: c.getAttribute('data-hub-age') || '18 to 35 Years',
        qualification: c.getAttribute('data-hub-qual') || 'Graduate'
      }, profile);
      var statusEl = c.querySelector('.hub-status');
      if (statusEl && res.checked) {
        statusEl.textContent = res.eligible ? '✅ Eligible' : '⚠️ Check Criteria';
        statusEl.style.background = res.eligible ? '#dcfce7' : '#fef3c7';
        statusEl.style.color = res.eligible ? '#166534' : '#92400e';
      }
    }
  }

  function autoMount() {
    var widgets = document.querySelectorAll('[data-fjd-eligibility-widget]');
    for (var i = 0; i < widgets.length; i++) {
      mountStaticJobWidget(widgets[i]);
    }
    mountHubCards(getProfile());
  }

  global.FJDEligibility = {
    getProfile: getProfile,
    saveProfile: saveProfile,
    clearProfile: clearProfile,
    getSavedIds: getSavedIds,
    getAppliedIds: getAppliedIds,
    toggleApplied: function (id) { return toggleListId(APPLIED_KEY, id); },
    evaluateJob: evaluateJob,
    getDaysRemaining: getDaysRemaining,
    mountAll: autoMount
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', autoMount);
  } else {
    autoMount();
  }
})(window);
