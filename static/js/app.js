/**
 * VoiceIntel Online — Application Controller
 * One source of truth for the Voice Intelligence System.
 */

// === STATE ===
let currentJobId = null;
let timerInterval = null;
let elapsedSeconds = 0;
let pipelineStageIndex = 0;
const stages = ['upload', 'stt', 'classify', 'extract', 'validate'];
let currentVoice = 'us';
let isRecording = false;
let mediaRecorder = null;
let recordedChunks = [];

// === ELEMENTS ===
const elements = {
    uploadCard: document.getElementById('uploadCard'),
    fileInput: document.getElementById('fileInput'),
    fileInfo: document.getElementById('fileInfo'),
    fileName: document.getElementById('fileName'),
    waveformContainer: document.getElementById('waveformContainer'),
    waveformBars: document.getElementById('waveformBars'),
    heroSection: document.getElementById('heroSection'),
    pipelineSection: document.getElementById('pipelineSection'),
    pipelineTrackerSection: document.getElementById('pipelineTrackerSection'),
    errorSection: document.getElementById('errorSection'),
    resultsSection: document.getElementById('resultsSection'),
    searchSection: document.getElementById('searchSection'),
    elapsedTime: document.getElementById('elapsedTime'),
    errorMsg: document.getElementById('errorMsg'),
    voiceLoadingIndicator: document.getElementById('voiceLoadingIndicator'),
    voiceAudioPlayer: document.getElementById('voiceAudioPlayer'),
    topSearchInput: document.getElementById('topSearchInput'),
    aiChatHistory: document.getElementById('aiChatHistory'),
    aiChatForm: document.getElementById('aiChatForm'),
    aiChatInput: document.getElementById('aiChatInput'),
    liveTranscriptPreview: document.getElementById('liveTranscriptPreview'),
};

// === INITIALIZATION ===
document.addEventListener('DOMContentLoaded', () => {
    console.log('VoiceIntel Online: Initialized.');
    setupEventListeners();
    setupCompatibility();
});

function setupEventListeners() {
    // File Upload
    elements.uploadCard?.addEventListener('dragover', (e) => { e.preventDefault(); elements.uploadCard.classList.add('dragover'); });
    elements.uploadCard?.addEventListener('dragleave', () => elements.uploadCard.classList.remove('dragover'));
    elements.uploadCard?.addEventListener('drop', (e) => {
        e.preventDefault();
        elements.uploadCard.classList.remove('dragover');
        if (e.dataTransfer.files.length) processFile(e.dataTransfer.files[0]);
    });
    
    // Explicit Binding for buttons
    document.getElementById('chooseFileBtn')?.addEventListener('click', () => elements.fileInput.click());
    elements.fileInput?.addEventListener('change', (e) => {
        if (e.target.files.length) processFile(e.target.files[0]);
    });

    // Recording Buttons
    document.getElementById('startAudioBtn')?.addEventListener('click', toggleAudioRecording);
    document.getElementById('screenRecordBtn')?.addEventListener('click', toggleScreenRecording);

    // Search
    elements.topSearchInput?.addEventListener('keydown', handleSearch);

    // AI Chat
    elements.aiChatForm?.addEventListener('submit', handleAiChat);
}

// === CORE WORKFLOW ===

async function processFile(file) {
    console.log('VoiceIntel: Processing file', file.name);
    // Show local UI state
    if(elements.fileName) elements.fileName.textContent = `📎 ${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB)`;
    if(elements.fileInfo) elements.fileInfo.style.display = 'block';
    elements.uploadCard?.classList.add('file-selected');
    showWaveform();

    // Reset Sections
    elements.errorSection.style.display = 'none';
    elements.resultsSection.style.display = 'none';
    
    // Immediate Start
    startPipeline();

    // Prepare upload
    const formData = new FormData();
    formData.append('file', file);

    try {
        console.log('VoiceIntel: Hit backend /upload...');
        const res = await fetch('/upload', { method: 'POST', body: formData });
        
        if (!res.ok) throw new Error(`Backend Error ${res.status}: ${res.statusText}`);
        
        const rawData = await res.json();
        console.log('VoiceIntel: Backend response received', rawData);

        if (!rawData.success || rawData.data?.status === 'failed') {
            showError(rawData.error || rawData.data?.error || 'Processing failed');
            return;
        }

        const data = rawData.data;
        currentJobId = data.job_id;
        startProgressStream(data.job_id);
        pollStatus(data.job_id);
    } catch (err) {
        console.error('VoiceIntel: Upload failed', err);
        showError('Connection Failed: ' + err.message);
    }
}

function startPipeline() {
    elements.pipelineSection.style.display = 'flex';
    if (elements.pipelineTrackerSection) elements.pipelineTrackerSection.style.display = 'block';
    pipelineStageIndex = 0;
    updatePipelineStage(0);
    elapsedSeconds = 0;
    if (elements.elapsedTime) elements.elapsedTime.textContent = '00:00';
    if (timerInterval) clearInterval(timerInterval);
    timerInterval = setInterval(() => {
        elapsedSeconds++;
        const m = String(Math.floor(elapsedSeconds / 60)).padStart(2, '0');
        const s = String(elapsedSeconds % 60).padStart(2, '0');
        if (elements.elapsedTime) elements.elapsedTime.textContent = `${m}:${s}`;
    }, 1000);
}

function updatePipelineStage(idx) {
    pipelineStageIndex = idx;
    document.querySelectorAll('.pipeline-stage').forEach((el, i) => {
        const dot = el.querySelector('.pipeline-dot');
        const checkIcon = el.querySelector('.check-icon');
        const numIcon = el.querySelector('.num-icon');
        
        el.classList.remove('active', 'completed');
        if (checkIcon) checkIcon.style.display = 'none';
        if (numIcon) numIcon.style.display = 'block';

        if (i < idx) {
            el.classList.add('completed');
            if (checkIcon) checkIcon.style.display = 'block';
            if (numIcon) numIcon.style.display = 'none';
        } else if (i === idx) {
            el.classList.add('active');
        }
    });

    const progressLine = document.getElementById('pipelineProgressLine');
    if (progressLine) {
        const pct = (idx / (stages.length - 1)) * 100;
        progressLine.style.width = Math.min(100, pct) + '%';
    }
}

async function pollStatus(jobId) {
    const poll = setInterval(async () => {
        try {
            const res = await fetch(`/status/${jobId}`);
            const rawData = await res.json();

            if (!rawData.success && rawData.error !== "Job not found") {
                clearInterval(poll);
                showError(rawData.error);
                return;
            }
            if (!rawData.success) return; // Keep polling if 404

            const data = rawData.data;
            if (data.status === 'completed') {
                clearInterval(poll);
                completePipeline();
                setTimeout(() => {
                    elements.pipelineSection.style.display = 'none';
                    if (elements.pipelineTrackerSection) elements.pipelineTrackerSection.style.display = 'none';
                    elements.heroSection.style.display = 'none';
                    renderResults(data);
                }, 1000);
            } else if (data.status === 'failed') {
                clearInterval(poll);
                showError(data.error || 'Processing failed');
            }
        } catch (err) { /* keep polling */ }
    }, 2500);
}

function completePipeline() {
    updatePipelineStage(stages.length);
    if (timerInterval) clearInterval(timerInterval);
}

function startProgressStream(jobId) {
    const phaseToStage = {
        'transcribing': 0, 'diarizing': 0,
        'retrieving_context': 1, 'analyzing': 2,
        'indexing': 3, 'completed': 4,
    };
    try {
        const evtSource = new EventSource(`/stream/${jobId}`);
        evtSource.addEventListener('progress', (e) => {
            const data = JSON.parse(e.data);
            const stageIdx = phaseToStage[data.phase] || 0;
            updatePipelineStage(stageIdx);
            if (data.partial_transcript && elements.liveTranscriptPreview) {
                elements.liveTranscriptPreview.style.display = 'block';
                elements.liveTranscriptPreview.querySelector('p').textContent = data.partial_transcript.substring(0, 300) + '...';
            }
        });
        evtSource.onerror = () => evtSource.close();
    } catch (e) { console.log('SSE Unavailable'); }
}

// === UI RENDERING ===

function renderResults(data) {
    const sd = data.structured_data || {};
    elements.resultsSection.style.display = 'block';
    const confidence = ((data.confidence_score || 0) * 100).toFixed(1);

    let html = `
    <div class="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 mb-4">
        <div>
            <h2 class="text-3xl font-black font-headline text-on-surface tracking-tight">Intelligence Output</h2>
            <p class="text-stone-500 text-sm mt-1">AI-generated analysis complete</p>
        </div>
        <div class="flex flex-wrap gap-2 items-center">
            <span class="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-emerald-50 text-emerald-700 text-[11px] font-bold border border-emerald-200 tracking-wider">
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span> COMPLETE
            </span>
            <span class="px-3 py-1.5 rounded-full bg-primary-container/40 text-on-primary-container text-[11px] font-bold border border-primary-fixed/30">${confidence}% ACCURACY</span>
            <button class="px-4 py-2 rounded-xl bg-gradient-to-r from-primary to-primary-fixed-dim text-on-primary hover:brightness-110 font-bold shadow-md active:scale-95 transition-all text-xs" onclick="downloadReport('${data.job_id}')">📄 Report</button>
            <button class="px-4 py-2 rounded-xl bg-secondary text-white hover:brightness-110 font-bold shadow-md active:scale-95 transition-all text-xs" onclick="downloadAudio('${data.job_id}')">🎵 Audio</button>
        </div>
    </div>
    <div class="bg-white/70 rounded-2xl p-5 border border-outline-variant/25 mb-6 shadow-sm">
        <div class="flex flex-col sm:flex-row sm:items-center gap-4 flex-wrap">
            <div class="flex items-center gap-2.5 shrink-0">
                <div class="w-9 h-9 rounded-xl bg-primary-container/40 flex items-center justify-center border border-primary-fixed/20"><span class="material-symbols-outlined text-primary text-lg" style="font-variation-settings:'FILL' 1;">record_voice_over</span></div>
                <div><p class="text-[12px] font-bold text-on-surface">Audio Summary Voice</p><p class="text-[10px] text-stone-400">Select accent — generates on demand</p></div>
            </div>
            <div class="flex gap-2 flex-wrap">
                <button onclick="selectVoice('${data.job_id}', 'us', this)" class="voice-pill-btn flex items-center gap-2 px-4 py-2 rounded-xl text-[12px] font-semibold border ${currentVoice==='us' ? 'border-primary/30 bg-primary-container/50 text-primary' : 'border-outline-variant/40 text-stone-500'} transition-all">🇺🇸 Standard US</button>
                <button onclick="selectVoice('${data.job_id}', 'uk', this)" class="voice-pill-btn flex items-center gap-2 px-4 py-2 rounded-xl text-[12px] font-semibold border border-outline-variant/40 text-stone-500 hover:text-primary transition-all">🇬🇧 British</button>
                <button onclick="selectVoice('${data.job_id}', 'au', this)" class="voice-pill-btn flex items-center gap-2 px-4 py-2 rounded-xl text-[12px] font-semibold border border-outline-variant/40 text-stone-500 hover:text-primary transition-all">🇦🇺 Australian</button>
            </div>
            <div class="flex items-center gap-3 ml-auto">
                <span id="voiceLoadingIndicator" class="hidden text-[11px] text-primary font-mono flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-primary animate-ping"></span> Generating...</span>
                <audio id="voiceAudioPlayer" controls class="h-9 w-52 rounded-full" style="color-scheme:light"></audio>
            </div>
        </div>
    </div>
    <div class="grid xl:grid-cols-12 gap-6">
        <div class="xl:col-span-8 space-y-6">
            ${sd.executive_summary ? `<div class="bg-white border border-outline-variant/20 rounded-2xl p-8 shadow-sm overflow-hidden relative"><div class="absolute top-0 right-0 w-28 h-28 bg-primary-container/20 rounded-bl-full -mr-6 -mt-6 pointer-events-none"></div><div class="flex items-center gap-3 mb-4"><div class="p-2 bg-secondary-container rounded-xl text-on-secondary-container"><span class="material-symbols-outlined" style="font-variation-settings:'FILL' 1;">auto_awesome</span></div><h3 class="text-lg font-bold text-on-surface">Executive Summary</h3></div><p class="text-on-surface-variant leading-relaxed">${sd.executive_summary}</p></div>` : ''}
            <div class="grid md:grid-cols-2 gap-6">
                ${sd.key_points ? `<div class="bg-white border border-outline-variant/20 rounded-2xl p-6 shadow-sm"><h4 class="text-base font-bold mb-4 flex items-center gap-2"><span class="material-symbols-outlined text-primary" style="font-variation-settings:'FILL' 1;">list_alt</span> Key Points</h4><ul class="space-y-3">${sd.key_points.map(kp => `<li class="flex gap-3 text-sm text-on-surface-variant"><span class="w-1.5 h-1.5 rounded-full bg-primary mt-1.5 shrink-0"></span>${kp}</li>`).join('')}</ul></div>` : ''}
                ${sd.action_items ? `<div class="bg-primary/5 border border-primary/10 rounded-2xl p-6 shadow-sm"><h4 class="text-base font-bold mb-4 flex items-center gap-2"><span class="material-symbols-outlined text-primary" style="font-variation-settings:'FILL' 1;">task_alt</span> Action Items</h4><div class="space-y-3">${sd.action_items.map((ai, idx) => {
                    const taskStr = typeof ai === 'string' ? ai : (ai.task || ai.title || 'Action item');
                    const gcalUrl = `https://calendar.google.com/calendar/render?action=TEMPLATE&text=${encodeURIComponent('Task: ' + taskStr)}&details=${encodeURIComponent('Action item extracted by VoiceIntel AI')}`;
                    return `<div class="bg-white p-3.5 rounded-xl border border-outline-variant/15 flex items-center justify-between gap-3 hover:border-primary/30 transition-all">
                        <div class="min-w-0 flex-1">
                            <p class="text-sm font-semibold text-on-surface">${taskStr}</p>
                            ${ai.assignee ? `<p class="text-xs text-stone-400 mt-0.5">Assigned to: ${ai.assignee}</p>` : ''}
                        </div>
                        <a href="${gcalUrl}" target="_blank" class="px-2.5 py-1.5 rounded-lg bg-orange-100 text-amber-900 hover:bg-primary hover:text-white text-xs font-bold transition-all flex items-center gap-1 shrink-0" title="Add to Google Calendar">
                            <span class="material-symbols-outlined text-sm">calendar_month</span> Add to Calendar
                        </a>
                    </div>`;
                }).join('')}</div></div>` : ''}
            </div>
            ${data.transcript ? `<div class="bg-white border border-outline-variant/20 rounded-2xl p-8 shadow-sm"><div class="flex justify-between items-center mb-4"><h4 class="text-base font-bold flex items-center gap-2"><span class="material-symbols-outlined text-primary">transcribe</span> Transcription</h4><button onclick="navigator.clipboard.writeText(window._lastResultData?.transcript||'')" class="text-primary text-xs font-bold flex items-center gap-1 hover:underline uppercase tracking-wider">Copy <span class="material-symbols-outlined text-sm">content_copy</span></button></div><div class="bg-surface-container-low rounded-xl p-5 border border-outline-variant/15 max-h-72 overflow-y-auto"><p class="text-sm text-on-surface-variant whitespace-pre-wrap font-mono text-[13px]">${data.transcript}</p></div></div>` : ''}
        </div>
        <div class="xl:col-span-4 space-y-6">
            <div class="bg-white border border-outline-variant/20 rounded-2xl p-6 shadow-sm"><h4 class="text-[11px] font-bold uppercase tracking-widest text-stone-400 mb-4">Stats</h4><div class="grid grid-cols-2 gap-3"><div class="p-4 rounded-xl bg-orange-50/50 text-center border border-orange-100"><div class="text-2xl font-black text-primary">${data.word_count || 0}</div><div class="text-[10px] text-stone-400 uppercase font-bold">Words</div></div><div class="p-4 rounded-xl bg-orange-50/50 text-center border border-orange-100"><div class="text-2xl font-black text-primary">${Math.floor((data.duration_seconds || 0)/60)}m</div><div class="text-[10px] text-stone-400 uppercase font-bold">Duration</div></div></div></div>
        </div>
    </div>`;

    elements.resultsSection.innerHTML = html;
    window._lastResultData = data;
    elements.resultsSection.scrollIntoView({ behavior: 'smooth' });

    // Auto-load sidebar & results voice players via authenticated fetch()
    const loadAuthAudio = async (playerEl, url, loaderEl) => {
        if (!playerEl) return;
        if (loaderEl) loaderEl.classList.remove('hidden');
        try {
            const res = await fetch(url);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const blob = await res.blob();
            if (playerEl._blobUrl) URL.revokeObjectURL(playerEl._blobUrl);
            const blobUrl = URL.createObjectURL(blob);
            playerEl._blobUrl = blobUrl;
            playerEl.src = blobUrl;
            playerEl.load();
        } catch (err) {
            console.error('Audio summary load failed:', err);
        } finally {
            if (loaderEl) loaderEl.classList.add('hidden');
        }
    };
    window._loadAuthAudio = loadAuthAudio;

    const sidebarPlayer = document.getElementById('sidebarVoicePlayer');
    const sidebarNoJob = document.getElementById('sidebarVoiceNoJobMsg');
    const sidebarDot = document.getElementById('sidebarVoiceLoadingDot');
    if (sidebarPlayer && data.job_id) {
        if (sidebarNoJob) sidebarNoJob.classList.add('hidden');
        loadAuthAudio(sidebarPlayer, `/audio-summary/${data.job_id}?voice=${currentVoice}`, sidebarDot);
    }

    const resultsLoader = document.getElementById('voiceLoadingIndicator');
    const resultsPlayer = document.getElementById('voiceAudioPlayer');
    if (resultsPlayer && data.job_id) {
        loadAuthAudio(resultsPlayer, `/audio-summary/${data.job_id}?voice=${currentVoice}`, resultsLoader);
    }

    // Update notification bell with action items from this meeting
    updateNotifBell(sd);
}

// === RECORDING ===

async function toggleAudioRecording() {
    if (isRecording) {
        if (mediaRecorder && mediaRecorder.state !== 'inactive') {
            mediaRecorder.stop();
            mediaRecorder.stream.getTracks().forEach(t => t.stop());
        }
        isRecording = false;
        if (timerInterval) clearInterval(timerInterval);
    } else {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
            recordedChunks = [];
            mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) recordedChunks.push(e.data); };
            mediaRecorder.onstop = () => handleRecordingComplete(new Blob(recordedChunks, { type: 'audio/webm' }));
            mediaRecorder.start();
            isRecording = true;
            elements.heroSection.style.display = 'none';
            elements.resultsSection.style.display = 'block';
            elements.resultsSection.innerHTML = `<div class="glass-panel p-12 text-center rounded-3xl min-h-[400px] flex flex-col items-center justify-center border border-orange-100 shadow-xl"><div class="w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center mb-6 rec-pulse border border-primary/20"><span class="material-symbols-outlined text-[40px] text-primary" style="font-variation-settings:'FILL'1">mic</span></div><h2 class="text-3xl font-black text-on-surface mb-2">Recording...</h2><div class="text-6xl font-mono text-primary font-bold mb-12 tracking-tight" id="audioTimer">00:00</div><button class="px-10 py-5 rounded-2xl font-bold text-white bg-red-600 shadow-lg active:scale-95" onclick="toggleAudioRecording()">Stop</button></div>`;
            elapsedSeconds = 0;
            if (timerInterval) clearInterval(timerInterval);
            timerInterval = setInterval(() => {
                elapsedSeconds++;
                const m = String(Math.floor(elapsedSeconds / 60)).padStart(2, '0');
                const s = String(elapsedSeconds % 60).padStart(2, '0');
                const el = document.getElementById('audioTimer');
                if(el) el.textContent = `${m}:${s}`;
            }, 1000);
        } catch (err) { showError('Mic access denied: ' + err.message); }
    }
}

function handleRecordingComplete(blob) {
    elements.resultsSection.innerHTML = `<div class="glass-panel p-12 text-center rounded-3xl min-h-[400px] flex flex-col items-center justify-center border border-orange-100 shadow-xl"><div class="w-20 h-20 rounded-full bg-emerald-50 flex items-center justify-center mb-6 border border-emerald-200"><span class="material-symbols-outlined text-[40px] text-emerald-600" style="font-variation-settings:'FILL'1">check_circle</span></div><h2 class="text-3xl font-black text-on-surface mb-2">Capture Complete</h2><div class="flex gap-4 mt-8"><button class="px-8 py-4 rounded-xl font-bold bg-white border border-outline-variant hover:bg-stone-50 active:scale-95" id="discardBtn">Discard</button><button class="px-8 py-4 rounded-xl font-bold text-white bg-primary hover:brightness-110 shadow-lg active:scale-95" id="analyzeBtn">Analyze Meeting</button></div></div>`;
    document.getElementById('discardBtn')?.addEventListener('click', resetUI);
    document.getElementById('analyzeBtn')?.addEventListener('click', () => {
        processFile(new File([blob], `capture_${Date.now()}.webm`, { type: 'audio/webm' }));
    });
}

// === COMPATIBILITY & OVERRIDES ===

function setupCompatibility() {
    // Override any leftover inline scripts
    window.toggleAudioRecording = toggleAudioRecording;
    window.toggleVoiceAccordion = () => {
        const panel = document.getElementById('voiceAccordionPanel');
        const chevron = document.getElementById('voiceAccordionChevron');
        panel?.classList.toggle('open');
        if (chevron) chevron.style.transform = panel?.classList.contains('open') ? 'rotate(180deg)' : 'rotate(0deg)';
    };
    window.sidebarSelectVoice = (voice) => {
        if (!currentJobId) { document.getElementById('sidebarVoiceNoJobMsg')?.classList.remove('hidden'); return; }
        document.getElementById('sidebarVoiceNoJobMsg')?.classList.add('hidden');
        document.querySelectorAll('.voice-model-pill').forEach(btn => btn.classList.remove('active'));
        document.getElementById(`sidebar-pill-${voice}`)?.classList.add('active');
        const player = document.getElementById('sidebarVoicePlayer');
        const dot = document.getElementById('sidebarVoiceLoadingDot');
        if (window._loadAuthAudio) {
            window._loadAuthAudio(player, `/audio-summary/${currentJobId}?voice=${voice}`, dot);
        }
    };
    window.loadArchive = async (id) => {
        try {
            const res = await fetch('/status/' + id);
            const rawData = await res.json();
            if(rawData.success && rawData.data.status === 'completed') { elements.heroSection.style.display = 'none'; renderResults(rawData.data); }
        } catch(e) { console.error(e); }
    };
    window.resetUI = resetUI;
    const downloadAuthFile = async (url, filename) => {
        try {
            const res = await fetch(url);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const blob = await res.blob();
            const blobUrl = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = blobUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(blobUrl);
        } catch (err) {
            console.error('Download failed:', err);
            alert('Download failed. Please try again.');
        }
    };
    window.downloadReport = (id) => downloadAuthFile(`/download-report/${id}`, `VoiceIntel_Report_${id.substring(0, 8)}.txt`);
    window.downloadAudio = (jobId) => downloadAuthFile(`/audio-summary/${jobId}?voice=${currentVoice}`, `VoiceIntel_Summary_${jobId.substring(0, 8)}.mp3`);
    window.selectVoice = (jobId, voice, btn) => {
        currentVoice = voice;
        document.querySelectorAll('.voice-pill-btn').forEach(b => {
            b.classList.remove('border-primary/30', 'bg-primary-container/50', 'text-primary');
            b.classList.add('border-outline-variant/40', 'text-stone-500');
        });
        btn.classList.add('border-primary/30', 'bg-primary-container/50', 'text-primary');
        const loader = document.getElementById('voiceLoadingIndicator');
        const player = document.getElementById('voiceAudioPlayer');
        if (window._loadAuthAudio) {
            window._loadAuthAudio(player, `/audio-summary/${jobId}?voice=${voice}`, loader);
        }
    };
}

// === SCREEN RECORDING ===

async function toggleScreenRecording() {
    if (isRecording) {
        if (mediaRecorder && mediaRecorder.state !== 'inactive') {
            mediaRecorder.stop();
            mediaRecorder.stream.getTracks().forEach(t => t.stop());
        }
        isRecording = false;
        if (timerInterval) clearInterval(timerInterval);
    } else {
        try {
            const screenStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
            // Try to mix in mic audio
            let combinedStream = screenStream;
            try {
                const micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
                const ctx = new AudioContext();
                const dest = ctx.createMediaStreamDestination();
                screenStream.getAudioTracks().forEach(t => ctx.createMediaStreamSource(new MediaStream([t])).connect(dest));
                micStream.getAudioTracks().forEach(t => ctx.createMediaStreamSource(new MediaStream([t])).connect(dest));
                combinedStream = new MediaStream([...screenStream.getVideoTracks(), ...dest.stream.getAudioTracks()]);
            } catch (e) { /* mic not available, proceed with screen audio only */ }

            mediaRecorder = new MediaRecorder(combinedStream, { mimeType: 'video/webm' });
            recordedChunks = [];
            mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) recordedChunks.push(e.data); };
            mediaRecorder.onstop = () => handleRecordingComplete(new Blob(recordedChunks, { type: 'video/webm' }));

            // Handle user stopping share via browser UI
            screenStream.getVideoTracks()[0].addEventListener('ended', () => {
                if (isRecording) toggleScreenRecording();
            });

            mediaRecorder.start();
            isRecording = true;
            elements.heroSection.style.display = 'none';
            elements.resultsSection.style.display = 'block';
            elements.resultsSection.innerHTML = `<div class="glass-panel p-12 text-center rounded-3xl min-h-[400px] flex flex-col items-center justify-center border border-orange-100 shadow-xl"><div class="w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center mb-6 rec-pulse border border-primary/20"><span class="material-symbols-outlined text-[40px] text-primary" style="font-variation-settings:'FILL'1">screen_share</span></div><h2 class="text-3xl font-black text-on-surface mb-2">Screen Recording...</h2><div class="text-6xl font-mono text-primary font-bold mb-12 tracking-tight" id="audioTimer">00:00</div><button class="px-10 py-5 rounded-2xl font-bold text-white bg-red-600 shadow-lg active:scale-95" onclick="toggleScreenRecording()">Stop</button></div>`;
            elapsedSeconds = 0;
            if (timerInterval) clearInterval(timerInterval);
            timerInterval = setInterval(() => {
                elapsedSeconds++;
                const m = String(Math.floor(elapsedSeconds / 60)).padStart(2, '0');
                const s = String(elapsedSeconds % 60).padStart(2, '0');
                const el = document.getElementById('audioTimer');
                if (el) el.textContent = `${m}:${s}`;
            }, 1000);
        } catch (err) {
            if (err.name !== 'NotAllowedError') showError('Screen capture failed: ' + err.message);
        }
    }
}

// === DROPDOWN TOGGLES ===

function toggleNotifDropdown() {
    document.getElementById('notifDropdown')?.classList.toggle('hidden');
    document.getElementById('userDropdown')?.classList.add('hidden');
}

function toggleUserDropdown() {
    document.getElementById('userDropdown')?.classList.toggle('hidden');
    document.getElementById('notifDropdown')?.classList.add('hidden');
}

// Close dropdowns when clicking outside
document.addEventListener('click', (e) => {
    if (!e.target.closest('#notifBellBtn') && !e.target.closest('#notifDropdown')) {
        document.getElementById('notifDropdown')?.classList.add('hidden');
    }
    if (!e.target.closest('#userSettingsBtn') && !e.target.closest('#userDropdown')) {
        document.getElementById('userDropdown')?.classList.add('hidden');
    }
});

// === NOTIFICATION BELL — Action Items ===

function updateNotifBell(structuredData) {
    const items = structuredData?.action_items || [];
    const badge = document.getElementById('notifBadge');
    const list = document.getElementById('notifTaskList');
    if (!list) return;

    if (items.length === 0) {
        badge?.classList.add('hidden');
        list.innerHTML = '<p class="text-xs text-stone-400 text-center py-6">No tasks yet. Analyze a meeting to see action items here.</p>';
        return;
    }

    // Show badge
    if (badge) {
        badge.textContent = items.length;
        badge.classList.remove('hidden');
    }

    // Populate task list
    list.innerHTML = items.map((ai, i) => `
        <div class="flex items-start gap-2.5 p-2.5 rounded-xl hover:bg-orange-50/50 transition-colors">
            <span class="material-symbols-outlined text-primary text-base mt-0.5 shrink-0" style="font-variation-settings:'FILL' 1;">priority_high</span>
            <div class="min-w-0">
                <p class="text-[13px] font-semibold text-on-surface leading-snug">${ai.task || ai.title || 'Action item'}</p>
                ${ai.assignee ? `<p class="text-[11px] text-stone-400 mt-0.5">Assigned to: ${ai.assignee}</p>` : ''}
            </div>
        </div>
    `).join('');
}

// === UTILS ===

function showWaveform() {
    elements.waveformContainer.style.display = 'block';
    elements.waveformBars.innerHTML = '';
    for (let i = 0; i < 40; i++) {
        const bar = document.createElement('div');
        bar.className = 'waveform-bar';
        const h = 10 + Math.random() * 30;
        bar.style.height = h + 'px';
        bar.style.animationDelay = (Math.random() * 1.5) + 's';
        elements.waveformBars.appendChild(bar);
    }
}

function showError(msg) {
    if (timerInterval) clearInterval(timerInterval);
    if (elements.pipelineSection) elements.pipelineSection.style.display = 'none';
    if (elements.pipelineTrackerSection) elements.pipelineTrackerSection.style.display = 'none';
    elements.errorSection.style.display = 'block';
    elements.errorMsg.textContent = msg;
}

function resetUI() {
    elements.heroSection.style.display = 'block';
    elements.uploadCard.style.display = 'block';
    elements.errorSection.style.display = 'none';
    elements.resultsSection.style.display = 'none';
    elements.pipelineSection.style.display = 'none';
    elements.pipelineTrackerSection.style.display = 'none';
    elements.uploadCard.classList.remove('file-selected');
    elements.fileInfo.style.display = 'none';
    elements.waveformContainer.style.display = 'none';
    elements.fileInput.value = '';
}

// Non-implemented features stubs
async function handleSearch(e) {
    if (e.key !== 'Enter') return;
    const query = e.target.value.trim();
    if (!query) return;

    console.log('VoiceIntel: Searching for', query);
    elements.heroSection.style.display = 'none';
    elements.resultsSection.style.display = 'block';
    elements.resultsSection.innerHTML = `
        <div class="flex items-center gap-3 mb-8">
            <button onclick="resetUI()" class="p-2 hover:bg-stone-100 rounded-lg text-stone-400 transition-all focus:outline-none"><span class="material-symbols-outlined">arrow_back</span></button>
            <h2 class="text-3xl font-black font-headline text-on-surface tracking-tight">Search Results: ${query}</h2>
        </div>
        <div class="space-y-4" id="searchContainer">
            <div class="py-20 text-center flex flex-col items-center gap-4">
                <span class="material-symbols-outlined text-4xl text-primary animate-spin">search</span>
                <p class="text-stone-400 font-medium">Searching meetings...</p>
            </div>
        </div>
    `;

    try {
        const res = await fetch(`/search-meetings?q=${encodeURIComponent(query)}`);
        const rawData = await res.json();
        const container = document.getElementById('searchContainer');
        
        if (!rawData.success) throw new Error(rawData.error || 'Search failed');
        const data = rawData.data;

        if (!data.results || data.results.length === 0) {
            container.innerHTML = `
                <div class="py-20 text-center bg-white/50 rounded-3xl border border-dashed border-outline-variant/30 text-stone-500 font-medium italic">
                    No semantic matches found for "${query}" in your intelligence history.
                </div>
            `;
            return;
        }

        container.innerHTML = data.results.map(r => `
            <div class="bg-white hover:bg-orange-50/50 border border-outline-variant/20 hover:border-primary/30 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all cursor-pointer group" onclick="loadArchive('${r.job_id}')">
                <div class="flex justify-between items-start mb-3">
                    <div class="flex items-center gap-2">
                        <span class="text-[10px] font-black text-primary uppercase tracking-[0.2em] border border-primary/20 px-2 py-1 rounded-md bg-primary/5">${r.domain || 'Intelligence'}</span>
                        <span class="text-[10px] font-bold text-stone-400">Match Accuracy: ${(r.relevance_score * 100).toFixed(0)}%</span>
                    </div>
                </div>
                <p class="text-on-surface-variant text-sm line-clamp-3 leading-relaxed mb-4 italic font-medium">"...${r.snippet}..."</p>
                <div class="flex items-center gap-2 text-[11px] font-black text-primary opacity-60 group-hover:opacity-100 transition-all uppercase tracking-widest">
                    Open Session Intelligence <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
                </div>
            </div>
        `).join('');
    } catch (err) {
        showError('Search communication failed: ' + err.message);
    }
}

async function showHistory() {
    elements.heroSection.style.display = 'none';
    elements.resultsSection.style.display = 'block';
    
    // Clear and show loading
    elements.resultsSection.innerHTML = `
        <div class="flex items-center gap-3 mb-8">
            <button onclick="resetUI()" class="p-2 hover:bg-stone-100 rounded-lg text-stone-400 transition-all focus:outline-none"><span class="material-symbols-outlined">arrow_back</span></button>
            <h2 class="text-3xl font-black font-headline text-on-surface tracking-tight">History</h2>
        </div>
        <div class="grid md:grid-cols-2 lg:grid-cols-2 gap-5" id="historyGrid">
            <div class="col-span-full py-20 text-center flex flex-col items-center gap-4">
                <span class="material-symbols-outlined text-4xl text-primary/20 animate-spin">data_usage</span>
                <p class="text-stone-400 font-medium">Loading history...</p>
            </div>
        </div>
    `;

    try {
        const res = await fetch('/jobs');
        const rawData = await res.json();
        if (!rawData.success) throw new Error(rawData.error || 'Failed to list jobs');
        
        const jobsMap = rawData.data || {};
        const grid = document.getElementById('historyGrid');
        
        const jobIds = Object.keys(jobsMap);
        if (jobIds.length === 0) {
            grid.innerHTML = `<div class="col-span-full py-20 text-center bg-white/50 rounded-3xl border border-dashed border-outline-variant/30 text-stone-500 font-medium italic">Your intelligence vault is currently empty.</div>`;
            return;
        }

        grid.innerHTML = jobIds.map(id => {
            const job = jobsMap[id];
            const date = new Date(job.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
            return `
            <div class="bg-white hover:bg-orange-50/50 border border-outline-variant/20 hover:border-primary/30 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all cursor-pointer group flex items-center justify-between" onclick="loadArchive('${id}')">
                <div class="flex items-center gap-4 min-w-0">
                    <div class="w-12 h-12 rounded-xl bg-primary/5 flex items-center justify-center text-primary group-hover:bg-primary group-hover:text-white transition-all border border-primary/10">
                        <span class="material-symbols-outlined text-2xl">description</span>
                    </div>
                    <div class="min-w-0 pr-4">
                        <p class="text-sm font-black text-on-surface truncate group-hover:text-primary transition-colors">${job.title || id.substring(0, 18) + '...'}</p>
                        <div class="flex items-center gap-2 mt-1">
                            <span class="text-[10px] text-stone-400 font-bold uppercase tracking-widest">${date}</span>
                            <span class="w-1 h-1 rounded-full bg-stone-300"></span>
                            <span class="text-[10px] text-primary/70 font-black uppercase tracking-widest">${job.status}</span>
                        </div>
                    </div>
                </div>
                <span class="material-symbols-outlined text-stone-300 group-hover:text-primary transition-all translate-x-0 group-hover:translate-x-1">chevron_right</span>
            </div>
            `;
        }).join('');
    } catch (err) {
        showError('History retrieval failed: ' + err.message);
    }
}

async function loadArchive(jobId) {
    if (!jobId) return;
    console.log('VoiceIntel: Loading intelligence for session', jobId);
    
    // Switch UI
    resetUI();
    elements.heroSection.style.display = 'none';
    elements.resultsSection.style.display = 'block';
    elements.resultsSection.innerHTML = `
        <div class="py-20 text-center flex flex-col items-center gap-4">
            <span class="material-symbols-outlined text-4xl text-primary animate-spin">hourglass_top</span>
            <p class="text-stone-400 font-medium">Loading session...</p>
        </div>
    `;

    try {
        const res = await fetch(`/status/${jobId}`);
        const rawData = await res.json();
        
        if (!rawData.success) throw new Error(rawData.error || 'Session not found');
        const data = rawData.data;
        
        if (data.status === 'completed' && data.structured_data) {
            currentJobId = data.job_id;
            renderResults(data.structured_data);
            
            // Add a "Reconstructed" badge next to the title
            const header = elements.resultsSection.querySelector('h1');
            if (header) {
                const badge = document.createElement('span');
                badge.className = 'ml-3 text-[10px] font-black uppercase tracking-[0.2em] bg-stone-100 text-stone-500 px-2 py-1 rounded-full align-middle border border-stone-200';
                badge.textContent = 'Archived Intelligence';
                header.appendChild(badge);
            }
        } else if (data.status === 'failed') {
            showError(`This intelligence session failed: ${data.error || 'Unknown error'}`);
        } else {
            showError('Session is still processing or has no intelligence yet.');
        }
    } catch (err) {
        showError('Archive connection failed: ' + err.message);
    }
}
window.loadArchive = loadArchive;

async function handleAiChat(e) {
    if (e) e.preventDefault();
    const prompt = elements.aiChatInput.value.trim();
    if (!prompt) return;

    // Clear input
    elements.aiChatInput.value = '';

    // Add User message
    const userMsg = document.createElement('div');
    userMsg.className = 'bg-primary text-white rounded-xl rounded-tr-sm p-3.5 max-w-[85%] self-end text-[13px] shadow-sm mb-3';
    userMsg.textContent = prompt;
    elements.aiChatHistory.appendChild(userMsg);
    elements.aiChatHistory.scrollTop = elements.aiChatHistory.scrollHeight;

    // Loading indicator
    const loader = document.createElement('div');
    loader.className = 'bg-stone-100 rounded-xl rounded-tl-sm p-3 border border-stone-200/50 max-w-[85%] self-start text-stone-400 text-[11px] animate-pulse italic';
    loader.textContent = 'AI is thinking...';
    elements.aiChatHistory.appendChild(loader);

    try {
        const res = await fetch('/ask-ai', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt, job_id: currentJobId })
        });
        const rawData = await res.json();
        loader.remove();

        const aiMsg = document.createElement('div');
        aiMsg.className = 'bg-primary-container/30 border border-primary-fixed/30 rounded-xl rounded-tl-sm p-3.5 max-w-[85%] self-start text-on-primary-container text-[13px] mb-2 shadow-sm';
        aiMsg.textContent = rawData.data?.response || rawData.error || 'Connection lost...';
        elements.aiChatHistory.appendChild(aiMsg);
        elements.aiChatHistory.scrollTop = elements.aiChatHistory.scrollHeight;
    } catch (err) {
        loader.remove();
        console.error(err);
    }
}
window.handleAiChat = handleAiChat;
