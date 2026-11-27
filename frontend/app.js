/**
 * LabPulse Voice — Frontend Controller
 * Voice-First Clinical Bench & Sample Recollection Workflow
 */

document.addEventListener('DOMContentLoaded', () => {
  // Application State
  const state = {
    isRecording: false,
    mediaRecorder: null,
    audioChunks: [],
    timerInterval: null,
    recordingSeconds: 0,
    parsedPayload: null,
    currentRawTranscript: "",
    currentConfidence: 1.0,
    currentFilter: "all",
    spokenReadbackEnabled: true,
    availableEngines: [],
    speechRecognitionInstance: null,
    liveSpeechTranscript: ""
  };

  // DOM Elements
  const micBtn = document.getElementById('micBtn');
  const recordStatus = document.getElementById('recordStatus');
  const recordTimer = document.getElementById('recordTimer');
  const rawTranscriptText = document.getElementById('rawTranscriptText');
  const engineSelect = document.getElementById('engineSelect');
  const audioFileInput = document.getElementById('audioFileInput');
  const readbackToggle = document.getElementById('readbackToggle');
  const confidenceBadge = document.getElementById('confidenceBadge');
  const ruleWarningsContainer = document.getElementById('ruleWarningsContainer');
  const rejectionReasonRow = document.getElementById('rejectionReasonRow');
  const tubeInferredTag = document.getElementById('tubeInferredTag');
  const toastNotice = document.getElementById('toastNotice');

  // Form Fields
  const fieldSampleId = document.getElementById('fieldSampleId');
  const fieldStatus = document.getElementById('fieldStatus');
  const fieldTestPanel = document.getElementById('fieldTestPanel');
  const fieldTubeType = document.getElementById('fieldTubeType');
  const fieldRejectionReason = document.getElementById('fieldRejectionReason');
  const fieldPatientName = document.getElementById('fieldPatientName');
  const fieldPatientPhone = document.getElementById('fieldPatientPhone');
  const fieldNotes = document.getElementById('fieldNotes');

  // Action Buttons
  const confirmBtn = document.getElementById('confirmBtn');
  const readbackBtn = document.getElementById('readbackBtn');
  const clearBtn = document.getElementById('clearBtn');

  // Metrics Ribbon
  const metricTotal = document.getElementById('metricTotal');
  const metricCollected = document.getElementById('metricCollected');
  const metricDispatched = document.getElementById('metricDispatched');
  const metricRejected = document.getElementById('metricRejected');

  // Tab & Ledger Elements
  const tabBtns = document.querySelectorAll('.tab-btn');
  const tabContents = document.querySelectorAll('.tab-content');
  const filterPills = document.querySelectorAll('.filter-pill');
  const ledgerTableBody = document.getElementById('ledgerTableBody');
  const recollectionContainer = document.getElementById('recollectionContainer');
  const auditListContainer = document.getElementById('auditListContainer');
  const badgeLedgerCount = document.getElementById('badgeLedgerCount');
  const badgeRecollectionCount = document.getElementById('badgeRecollectionCount');
  const badgeAuditCount = document.getElementById('badgeAuditCount');

  // -------------------------------------------------------------
  // Initialization
  // -------------------------------------------------------------
  async function init() {
    setupEventListeners();
    await checkHealthAndEngines();
    await refreshLedger();
    await refreshRecollectionQueue();
    await refreshAuditLogs();
  }

  function setupEventListeners() {
    // Microphone Toggle
    micBtn.addEventListener('click', toggleRecording);

    // Audio File Upload
    audioFileInput.addEventListener('change', handleAudioFileUpload);

    // Status Field Change (Toggle Rejection Reason)
    fieldStatus.addEventListener('change', handleStatusChange);

    // Dynamic Rule Re-evaluation on Field Edits
    [fieldSampleId, fieldStatus, fieldTestPanel, fieldTubeType, fieldRejectionReason].forEach(el => {
      el.addEventListener('change', triggerLocalRuleEvaluation);
    });

    // Form Action Buttons
    confirmBtn.addEventListener('click', handleConfirmAndSave);
    readbackBtn.addEventListener('click', () => speakClinicalReadback(getFormPayload()));
    clearBtn.addEventListener('click', resetForm);

    // Readback Toggle
    readbackToggle.addEventListener('change', (e) => {
      state.spokenReadbackEnabled = e.target.checked;
      showToast(state.spokenReadbackEnabled ? "Speech readback enabled" : "Speech readback disabled");
    });

    // Prompt Chips
    document.querySelectorAll('.prompt-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const text = chip.getAttribute('data-text');
        handleDirectTextParse(text);
      });
    });

    // Tab Switching
    tabBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        tabBtns.forEach(b => b.classList.remove('active'));
        tabContents.forEach(c => c.classList.remove('active'));
        btn.classList.add('active');
        const tabId = btn.getAttribute('data-tab');
        document.getElementById(tabId).classList.add('active');
      });
    });

    // Ledger Filters
    filterPills.forEach(pill => {
      pill.addEventListener('click', () => {
        filterPills.forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        state.currentFilter = pill.getAttribute('data-filter');
        refreshLedger();
      });
    });
  }

  // -------------------------------------------------------------
  // Health & Available STT Engines
  // -------------------------------------------------------------
  async function checkHealthAndEngines() {
    try {
      const res = await fetch('/api/health');
      if (res.ok) {
        const data = await res.json();
        updateMetrics(data.metrics);
        populateEngineSelect(data.engines);
      }
    } catch (err) {
      console.warn("Health check error:", err);
    }
  }

  function populateEngineSelect(enginesData) {
    if (!enginesData || !enginesData.engines) return;
    engineSelect.innerHTML = "";
    enginesData.engines.forEach(eng => {
      const opt = document.createElement('option');
      opt.value = eng.id;
      opt.textContent = `${eng.name} ${eng.available ? '' : '(No API Key)'}`;
      if (!eng.available && eng.id !== 'local') {
        opt.disabled = true;
      }
      engineSelect.appendChild(opt);
    });
    engineSelect.value = "local";
  }

  // -------------------------------------------------------------
  // Audio Capture & MediaRecorder Flow
  // -------------------------------------------------------------
  async function toggleRecording() {
    if (state.isRecording) {
      stopRecording();
    } else {
      await startRecording();
    }
  }

  async function startRecording() {
    try {
      // Enhanced microphone constraints for noise-free clinical speech capture
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          channelCount: 1
        }
      });
      state.audioChunks = [];
      state.liveSpeechTranscript = "";
      
      const mimeType = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : 'audio/ogg';
      state.mediaRecorder = new MediaRecorder(stream, { mimeType });

      state.mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) {
          state.audioChunks.push(e.data);
        }
      };

      state.mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(state.audioChunks, { type: mimeType });
        stream.getTracks().forEach(track => track.stop());
        await uploadAndTranscribeAudio(audioBlob, mimeType.includes('webm') ? 'webm' : 'ogg');
      };

      state.mediaRecorder.start(250); // Small slices ensure all audio buffers flush
      state.isRecording = true;
      micBtn.classList.add('recording');
      recordStatus.textContent = "Listening... Speak sample ID, test, tube, and status";
      startTimer();

      // Start Web Speech API live preview (en-IN)
      startWebSpeechPreview();

    } catch (err) {
      console.error("Microphone access error:", err);
      showToast("Microphone access unavailable. You can use audio upload or test prompt chips.");
      recordStatus.textContent = "Mic unavailable. Use audio upload or chips below.";
    }
  }

  function stopRecording() {
    if (!state.mediaRecorder || !state.isRecording) return;
    
    // Stop Web Speech API recognition instance cleanly
    if (state.speechRecognitionInstance) {
      try {
        state.speechRecognitionInstance.stop();
      } catch (e) {}
    }

    state.mediaRecorder.stop();
    state.isRecording = false;
    micBtn.classList.remove('recording');
    recordStatus.textContent = "Processing audio with faster-whisper CPU...";
    stopTimer();
  }

  function startTimer() {
    state.recordingSeconds = 0;
    recordTimer.textContent = "00:00";
    state.timerInterval = setInterval(() => {
      state.recordingSeconds++;
      const mins = String(Math.floor(state.recordingSeconds / 60)).padStart(2, '0');
      const secs = String(state.recordingSeconds % 60).padStart(2, '0');
      recordTimer.textContent = `${mins}:${secs}`;
    }, 1000);
  }

  function stopTimer() {
    if (state.timerInterval) {
      clearInterval(state.timerInterval);
      state.timerInterval = null;
    }
  }

  // Web Speech API Live Preview (en-IN & hi-IN support)
  function startWebSpeechPreview() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return;

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = 'en-IN';
      recognition.continuous = true;
      recognition.interimResults = true;

      recognition.onresult = (event) => {
        let fullTranscript = "";
        for (let i = 0; i < event.results.length; ++i) {
          fullTranscript += event.results[i][0].transcript + " ";
        }
        fullTranscript = fullTranscript.trim();
        if (fullTranscript) {
          state.liveSpeechTranscript = fullTranscript;
          rawTranscriptText.textContent = fullTranscript;
        }
      };

      recognition.onerror = (e) => {
        console.warn("Web Speech API notice:", e.error);
      };

      state.speechRecognitionInstance = recognition;
      recognition.start();
    } catch (e) {
      // Non-blocking fallback
    }
  }

  // -------------------------------------------------------------
  // Backend STT & Parse Call
  // -------------------------------------------------------------
  async function uploadAndTranscribeAudio(blob, ext) {
    try {
      const formData = new FormData();
      formData.append('audio', blob, `bench_audio.${ext}`);
      formData.append('engine', engineSelect.value);
      formData.append('language', 'en');
      if (state.liveSpeechTranscript) {
        formData.append('client_transcript', state.liveSpeechTranscript);
      }

      recordStatus.textContent = "Transcribing with CPU faster-whisper...";
      const res = await fetch('/api/transcribe', {
        method: 'POST',
        body: formData
      });

      if (!res.ok) {
        throw new Error(`Server returned ${res.status}`);
      }

      const data = await res.json();
      recordStatus.textContent = "Audio transcribed successfully";
      populateConfirmationCard(data);

    } catch (err) {
      console.error("Transcribe failed:", err);
      recordStatus.textContent = "Transcription error. Review or try prompt chips.";
      showToast("Transcription failed. Please try again.");
    }
  }

  async function handleAudioFileUpload(e) {
    const file = e.target.files[0];
    if (!file) return;
    const ext = file.name.split('.').pop() || 'webm';
    await uploadAndTranscribeAudio(file, ext);
  }

  async function handleDirectTextParse(text) {
    rawTranscriptText.textContent = text;
    try {
      const res = await fetch('/api/parse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text, confidence: 0.98 })
      });
      if (res.ok) {
        const data = await res.json();
        populateConfirmationCard({
          transcription: { transcript: text, confidence: 0.98 },
          parsed: data.parsed,
          rules: data.rules
        });
      }
    } catch (err) {
      console.error("Parse error:", err);
    }
  }

  // -------------------------------------------------------------
  // Confirmation Card Population & Rules Display
  // -------------------------------------------------------------
  function populateConfirmationCard(payload) {
    const transcription = payload.transcription || {};
    const parsed = payload.parsed || {};
    const rules = payload.rules || [];

    state.parsedPayload = parsed;
    state.currentRawTranscript = transcription.transcript || parsed.raw_transcript || "";
    state.currentConfidence = transcription.confidence || parsed.confidence || 1.0;

    // Raw Transcript Box
    rawTranscriptText.textContent = state.currentRawTranscript || "(No speech detected)";

    // Confidence Badge
    const pct = Math.round(state.currentConfidence * 100);
    confidenceBadge.textContent = `Confidence: ${pct}%`;
    confidenceBadge.style.color = pct < 65 ? "var(--amber-ink)" : "var(--ink-forest)";

    // Fill Form Fields
    fieldSampleId.value = parsed.sample_id || "";
    fieldStatus.value = parsed.status || "Collected";
    fieldTestPanel.value = parsed.test_panel || "CBC";
    fieldTubeType.value = parsed.tube_type || "EDTA";
    fieldRejectionReason.value = parsed.rejection_reason || "";
    fieldPatientName.value = parsed.patient_name || "";
    fieldPatientPhone.value = parsed.patient_phone || "";
    fieldNotes.value = parsed.notes || "";

    // Tube Inferred Tag
    if (parsed.tube_inferred) {
      tubeInferredTag.style.display = "inline-block";
    } else {
      tubeInferredTag.style.display = "none";
    }

    // Toggle Rejection Reason visibility
    handleStatusChange();

    // Render Rule Warning Alerts
    renderRuleWarnings(rules);

    // Spoken Readback (if enabled)
    if (state.spokenReadbackEnabled) {
      speakClinicalReadback(getFormPayload());
    }
  }

  function handleStatusChange() {
    if (fieldStatus.value === "Rejected") {
      rejectionReasonRow.style.display = "flex";
      fieldRejectionReason.setAttribute('required', 'required');
    } else {
      rejectionReasonRow.style.display = "none";
      fieldRejectionReason.removeAttribute('required');
      fieldRejectionReason.value = "";
    }
  }

  function renderRuleWarnings(rules) {
    ruleWarningsContainer.innerHTML = "";
    if (!rules || rules.length === 0) return;

    rules.forEach(rule => {
      const alertDiv = document.createElement('div');
      const levelClass = rule.level.toLowerCase() === "amber" ? "amber" : "red";
      alertDiv.className = `rule-alert ${levelClass}`;
      alertDiv.innerHTML = `
        <span class="rule-alert-icon">⚠</span>
        <div>
          <strong>${escapeHtml(rule.code)}:</strong> ${escapeHtml(rule.message)}
        </div>
      `;
      ruleWarningsContainer.appendChild(alertDiv);
    });
  }

  async function triggerLocalRuleEvaluation() {
    const currentPayload = getFormPayload();
    try {
      const res = await fetch('/api/parse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: `${currentPayload.sample_id} ${currentPayload.test_panel} ${currentPayload.tube_type} ${currentPayload.status} ${currentPayload.rejection_reason || ''}`,
          confidence: state.currentConfidence
        })
      });
      if (res.ok) {
        const data = await res.json();
        renderRuleWarnings(data.rules);
      }
    } catch (e) {
      // Local check
    }
  }

  function getFormPayload() {
    return {
      sample_id: fieldSampleId.value.trim(),
      status: fieldStatus.value,
      test_panel: fieldTestPanel.value,
      tube_type: fieldTubeType.value,
      tube_inferred: tubeInferredTag.style.display !== "none",
      rejection_reason: fieldRejectionReason.value || null,
      patient_name: fieldPatientName.value.trim() || null,
      patient_phone: fieldPatientPhone.value.trim() || null,
      notes: fieldNotes.value.trim() || "",
      raw_transcript: state.currentRawTranscript,
      parsed_payload: state.parsedPayload || {}
    };
  }

  // -------------------------------------------------------------
  // Spoken Readback (SpeechSynthesis)
  // -------------------------------------------------------------
  function speakClinicalReadback(payload) {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel(); // Stop any pending utterances

    const id = payload.sample_id || "Vial";
    const test = payload.test_panel || "Test";
    const tube = payload.tube_type || "Tube";
    const status = payload.status || "Collected";

    let message = "";
    if (status === "Rejected") {
      const reason = payload.rejection_reason || "Quality alert";
      message = `${id}, ${test}, flagged Rejected due to ${reason}. Patient recollection required.`;
    } else {
      message = `${id}, ${test}, in ${tube} tube, logged as ${status}.`;
    }

    const utterance = new SpeechSynthesisUtterance(message);
    utterance.rate = 1.0;
    utterance.pitch = 1.0;
    window.speechSynthesis.speak(utterance);
  }

  // -------------------------------------------------------------
  // Confirm & Save Entry
  // -------------------------------------------------------------
  async function handleConfirmAndSave() {
    const payload = getFormPayload();

    if (!payload.sample_id) {
      showToast("Error: Sample ID is required to confirm.");
      fieldSampleId.focus();
      return;
    }

    if (payload.status === "Rejected" && !payload.rejection_reason) {
      showToast("Error: Please select a Rejection Reason for rejected vial.");
      fieldRejectionReason.focus();
      return;
    }

    try {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Saving...";

      const res = await fetch('/api/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to confirm sample");
      }

      const data = await res.json();
      showToast(`Sample ${payload.sample_id} successfully confirmed & logged.`);
      
      updateMetrics(data.metrics);
      await refreshLedger();
      await refreshRecollectionQueue();
      await refreshAuditLogs();
      resetForm();

    } catch (err) {
      console.error("Confirm error:", err);
      showToast(`Error: ${err.message}`);
    } finally {
      confirmBtn.disabled = false;
      confirmBtn.innerHTML = `
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="20 6 9 17 4 12"></polyline>
        </svg>
        Confirm & Save Entry
      `;
    }
  }

  function resetForm() {
    fieldSampleId.value = "";
    fieldStatus.value = "Collected";
    fieldTestPanel.value = "CBC";
    fieldTubeType.value = "EDTA";
    fieldRejectionReason.value = "";
    fieldPatientName.value = "";
    fieldPatientPhone.value = "";
    fieldNotes.value = "";
    tubeInferredTag.style.display = "none";
    rejectionReasonRow.style.display = "none";
    ruleWarningsContainer.innerHTML = "";
    rawTranscriptText.textContent = "Awaiting voice capture...";
    confidenceBadge.textContent = "Confidence: 100%";
    confidenceBadge.style.color = "var(--ink-forest)";
    state.parsedPayload = null;
    state.currentRawTranscript = "";
  }

  // -------------------------------------------------------------
  // Data Refresh: Ledger, Recollection Queue, Audit Logs
  // -------------------------------------------------------------
  async function refreshLedger() {
    try {
      const url = state.currentFilter === 'all' ? '/api/samples' : `/api/samples?status=${state.currentFilter}`;
      const res = await fetch(url);
      if (!res.ok) return;
      const data = await res.json();
      renderLedgerTable(data.samples);
      badgeLedgerCount.textContent = data.metrics.total;
      updateMetrics(data.metrics);
    } catch (err) {
      console.error("Ledger refresh error:", err);
    }
  }

  function renderLedgerTable(samples) {
    ledgerTableBody.innerHTML = "";

    if (!samples || samples.length === 0) {
      ledgerTableBody.innerHTML = `
        <tr>
          <td colspan="7">
            <div class="empty-state">
              <h3 class="empty-title">Zero Vials in Registry</h3>
              <p class="empty-desc">
                The database begins clean with 0 seeded rows. Phlebotomists and bench technicians can speak a sample ID or click a test prompt chip above to create the first live entry.
              </p>
            </div>
          </td>
        </tr>
      `;
      return;
    }

    samples.forEach(s => {
      const tr = document.createElement('tr');
      const statusClass = s.status ? s.status.toLowerCase() : "collected";
      const timeStr = formatIsoTime(s.created_at);
      const patientDisplay = s.patient_name ? `${escapeHtml(s.patient_name)} ${s.patient_phone ? '(' + escapeHtml(s.patient_phone) + ')' : ''}` : '—';
      const reasonDisplay = s.rejection_reason ? `<strong>${escapeHtml(s.rejection_reason)}</strong>` : (s.notes ? escapeHtml(s.notes) : '—');

      tr.innerHTML = `
        <td><strong>${escapeHtml(s.sample_id)}</strong></td>
        <td>${patientDisplay}</td>
        <td>${escapeHtml(s.test_panel)}</td>
        <td>${escapeHtml(s.tube_type)} ${s.tube_inferred ? '<span class="inferred-pill">Inferred</span>' : ''}</td>
        <td><span class="status-pill ${statusClass}">${escapeHtml(s.status)}</span></td>
        <td>${reasonDisplay}</td>
        <td>${timeStr}</td>
      `;
      ledgerTableBody.appendChild(tr);
    });
  }

  async function refreshRecollectionQueue() {
    try {
      const res = await fetch('/api/recollection-queue');
      if (!res.ok) return;
      const data = await res.json();
      renderRecollectionQueue(data.queue);
      badgeRecollectionCount.textContent = data.count;
    } catch (err) {
      console.error("Recollection refresh error:", err);
    }
  }

  function renderRecollectionQueue(queue) {
    recollectionContainer.innerHTML = "";

    if (!queue || queue.length === 0) {
      recollectionContainer.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <h3 class="empty-title">Recollection Queue Clear</h3>
          <p class="empty-desc">
            No rejected vials currently require patient recall. When a sample is flagged for Hemolysis, Clotting, or Fasting Missing, a tailored WhatsApp message will appear here.
          </p>
        </div>
      `;
      return;
    }

    queue.forEach(item => {
      const card = document.createElement('div');
      card.className = "recollection-card";
      const patientName = item.patient_name || "Patient";
      const sampleId = item.sample_id;
      const test = item.test_panel;
      const reason = item.rejection_reason || "Quality Recall";
      const whatsappText = item.whatsapp_message || "";

      card.innerHTML = `
        <div class="recollection-top">
          <div>
            <span class="eyebrow" style="color:var(--amber-ink);">Sample ${escapeHtml(sampleId)}</span>
            <h3 style="font-family:var(--font-serif); font-size:22px; font-weight:300; color:var(--ink-forest); margin-top:2px;">
              ${escapeHtml(patientName)}
            </h3>
            <span style="font-size:12.5px; color:var(--text-muted);">${escapeHtml(test)} · <strong style="color:var(--amber-ink);">${escapeHtml(reason)}</strong></span>
          </div>
          <span class="status-pill rejected">RECALL</span>
        </div>

        <div class="whatsapp-box" id="msg-${escapeHtml(sampleId)}">${escapeHtml(whatsappText)}</div>

        <button class="copy-btn" data-msg="${encodeURIComponent(whatsappText)}" data-id="${escapeHtml(sampleId)}">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
          </svg>
          1-Click Copy WhatsApp Message
        </button>
      `;

      const btn = card.querySelector('.copy-btn');
      btn.addEventListener('click', () => {
        const textToCopy = decodeURIComponent(btn.getAttribute('data-msg'));
        const sid = btn.getAttribute('data-id');
        copyToClipboard(textToCopy);
        showToast(`WhatsApp recall message copied for ${sid}`);
      });

      recollectionContainer.appendChild(card);
    });
  }

  async function refreshAuditLogs() {
    try {
      const res = await fetch('/api/audit-logs');
      if (!res.ok) return;
      const data = await res.json();
      renderAuditLogs(data.logs);
      badgeAuditCount.textContent = data.total;
    } catch (err) {
      console.error("Audit log error:", err);
    }
  }

  function renderAuditLogs(logs) {
    auditListContainer.innerHTML = "";

    if (!logs || logs.length === 0) {
      auditListContainer.innerHTML = `
        <div class="empty-state">
          <h3 class="empty-title">Audit Trail Ready</h3>
          <p class="empty-desc">
            Append-only clinical audit logs record raw speech transcript, parsed payload, final confirmed entry, and any technician corrections to satisfy ISO 15189 compliance.
          </p>
        </div>
      `;
      return;
    }

    logs.forEach(log => {
      const item = document.createElement('div');
      item.className = "audit-item";
      const timeStr = formatIsoTime(log.created_at);
      const edits = Array.isArray(log.edits_made) ? log.edits_made : [];

      let editsHtml = "";
      if (edits.length > 0) {
        const editDetails = edits.map(e => `<strong>${e.field}</strong>: "${e.parsed_value || 'None'}" → "${e.confirmed_value}"`).join(', ');
        editsHtml = `<div class="audit-edits-tag">✎ Technician Corrections: ${editDetails}</div>`;
      } else {
        editsHtml = `<div style="font-size:12px; color:var(--ink-forest); font-weight:500;">✓ Confirmed with zero edits</div>`;
      }

      item.innerHTML = `
        <div class="audit-header">
          <span class="audit-id">Audit Log #${log.id} · Sample ${escapeHtml(log.sample_id)}</span>
          <span class="audit-timestamp">${timeStr}</span>
        </div>
        <div class="audit-speech">
          " ${escapeHtml(log.raw_transcript || 'Direct entry / No transcript')} "
        </div>
        ${editsHtml}
      `;
      auditListContainer.appendChild(item);
    });
  }

  // -------------------------------------------------------------
  // Helpers
  // -------------------------------------------------------------
  function updateMetrics(metrics) {
    if (!metrics) return;
    metricTotal.textContent = metrics.total;
    metricCollected.textContent = metrics.collected;
    metricDispatched.textContent = metrics.dispatched;
    metricRejected.textContent = metrics.rejected;
  }

  function showToast(msg) {
    toastNotice.textContent = msg;
    toastNotice.style.display = "block";
    setTimeout(() => {
      toastNotice.style.display = "none";
    }, 3200);
  }

  function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
  }

  function formatIsoTime(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch (e) {
      return isoStr;
    }
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  // Run on start
  init();
});
