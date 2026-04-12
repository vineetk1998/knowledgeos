// KnowledgeOS Timeline UI — Option C: Ribbon + Swimlane
(function () {
'use strict';

// === Config ===
const ROW_HEIGHT = 36;
const MIN_BRUSH_FRAC = 0.02; // min 2% of ribbon width

// === Color map ===
const COLORS = {
    browser: '#4ecdc4', ide: '#ff6b6b', communication: '#ffd93d',
    idle: '#6c757d', other: '#a29bfe',
};

// === State ===
let currentDate = new Date().toISOString().slice(0, 10);
let groupBy = 'domain'; // 'app' | 'domain'
let timelineData = null;
let flatSegments = [];
let availableDates = [];
let brushLeft = 0;   // fraction 0-1
let brushRight = 1;  // fraction 0-1
let selectedActivityId = null;
let searchMode = false;
let debounceTimer = null;
let nowTimer = null;
let expandedIds = new Set();

// === DOM ===
const $ = id => document.getElementById(id);
const $header = $('header');
const $searchInput = $('search-input');
const $searchClear = $('search-clear');
const $datePrev = $('date-prev');
const $dateNext = $('date-next');
const $dateDisplay = $('date-display');
const $dateDropdown = $('date-dropdown');
const $dateList = $('date-list');
const $searchResults = $('search-results');
const $searchResultsHeader = $('search-results-header');
const $searchResultsList = $('search-results-list');
const $ribbonTimeLabels = $('ribbon-time-labels');
const $ribbonWrapper = $('ribbon-wrapper');
const $ribbonCanvas = $('ribbon-canvas');
const $brush = $('brush');
const $dimLeft = $('ribbon-dim-left');
const $dimRight = $('ribbon-dim-right');
const $swimlaneCorner = $('swimlane-corner');
const $swimlaneTimeAxis = $('swimlane-time-axis');
const $swimlaneLabels = $('swimlane-labels');
const $swimlaneBars = $('swimlane-bars');
const $loading = $('loading');
const $emptyState = $('empty-state');
const $errorBanner = $('error-banner');
const $errorMessage = $('error-message');
const $errorDismiss = $('error-dismiss');
const $tooltip = $('tooltip');
const $detailPanel = $('detail-panel');
const $detailTitle = $('detail-title');
const $detailClose = $('detail-close');
const $detailContent = $('detail-content');

// === Helpers ===
function esc(s) {
    const d = document.createElement('div');
    d.textContent = s || '';
    return d.innerHTML;
}
function parseTime(iso) { return new Date(iso); }
function timeToMinutes(d) { return d.getHours() * 60 + d.getMinutes(); }
function parseHHMM(s) { const [h, m] = s.split(':').map(Number); return h * 60 + m; }
function formatHHMM(mins) {
    const h = Math.floor(mins / 60), m = mins % 60;
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}
function formatTime(iso) {
    return parseTime(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}
function formatDuration(sec) {
    if (sec < 60) return '<1m';
    const m = Math.floor(sec / 60);
    if (m < 60) return m + 'm';
    const h = Math.floor(m / 60), rm = m % 60;
    return rm ? `${h}h ${rm}m` : `${h}h`;
}
function segColor(cat) { return COLORS[cat] || COLORS.other; }

// === API ===
async function apiFetch(url) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
}
function showError(msg) {
    $errorMessage.textContent = msg;
    $errorBanner.classList.remove('hidden');
}

// === Init ===
document.addEventListener('DOMContentLoaded', () => {
    fetchDates();
    fetchTimeline(currentDate);
    setupEvents();
});

async function fetchDates() {
    try {
        const data = await apiFetch('/api/dates');
        availableDates = data.dates || [];
    } catch (e) { showError('Failed to load dates'); }
}

async function fetchTimeline(date) {
    currentDate = date;
    $dateDisplay.textContent = formatDateDisplay(date);
    $loading.classList.remove('hidden');
    $emptyState.classList.add('hidden');
    exitSearch();
    closeDetail();
    try {
        const data = await apiFetch(`/api/timeline?date=${date}&group_by=${groupBy}`);
        timelineData = data;
        flatSegments = flattenSegments(data.activities || []);
        brushLeft = 0; brushRight = 1; expandedIds.clear();
        $loading.classList.add('hidden');
        if (!data.activities || data.activities.length === 0) {
            $emptyState.classList.remove('hidden');
            clearRibbon(); clearSwimlane();
        } else {
            renderAll();
        }
    } catch (e) {
        $loading.classList.add('hidden');
        showError('Failed to load timeline');
    }
}

function formatDateDisplay(d) {
    const dt = new Date(d + 'T12:00:00');
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

// === Flatten activities into sequential segments for the ribbon ===
function flattenSegments(activities) {
    const segs = [];
    for (const act of activities) {
        for (const seg of act.segments) {
            segs.push({ ...seg, category: act.category, label: act.label, activityId: act.id });
        }
    }
    segs.sort((a, b) => a.start_time.localeCompare(b.start_time));
    return segs;
}

// === Render everything ===
function renderAll() {
    renderRibbon();
    updateBrushDOM();
    renderSwimlane();
    updateNowLine();
}

// === RIBBON ===
function renderRibbon() {
    if (!timelineData) return;
    const { time_range } = timelineData;
    const startMin = parseHHMM(time_range.start);
    const endMin = parseHHMM(time_range.end);
    const totalMin = endMin - startMin || 1;
    const wrapperW = $ribbonWrapper.clientWidth;

    // Time labels
    $ribbonTimeLabels.innerHTML = '';
    const hourStart = Math.ceil(startMin / 60) * 60;
    for (let m = hourStart; m <= endMin; m += 60) {
        const frac = (m - startMin) / totalMin;
        const span = document.createElement('span');
        span.style.left = (frac * 100) + '%';
        span.textContent = formatHHMM(m);
        $ribbonTimeLabels.appendChild(span);
    }

    // Canvas
    const canvas = $ribbonCanvas;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = wrapperW * dpr;
    canvas.height = 36 * dpr;
    canvas.style.width = wrapperW + 'px';
    canvas.style.height = '36px';
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, wrapperW, 36);

    for (const seg of flatSegments) {
        const s = timeToMinutes(parseTime(seg.start_time));
        const e = seg.end_time ? timeToMinutes(parseTime(seg.end_time)) : s + 1;
        const x = ((s - startMin) / totalMin) * wrapperW;
        const w = Math.max(((e - s) / totalMin) * wrapperW, 1);
        ctx.fillStyle = segColor(seg.category);
        ctx.globalAlpha = seg.category === 'idle' ? 0.35 : 0.75;
        ctx.beginPath();
        ctx.roundRect(x + 0.5, 1, Math.max(w - 1, 1), 34, 2);
        ctx.fill();
    }
    ctx.globalAlpha = 1;
}

function clearRibbon() {
    $ribbonTimeLabels.innerHTML = '';
    const ctx = $ribbonCanvas.getContext('2d');
    ctx.clearRect(0, 0, $ribbonCanvas.width, $ribbonCanvas.height);
    $dimLeft.style.width = '0';
    $dimRight.style.width = '0';
    $brush.style.left = '0';
    $brush.style.width = '100%';
}

// === BRUSH ===
function updateBrushDOM() {
    const pctL = brushLeft * 100, pctR = brushRight * 100;
    $brush.style.left = pctL + '%';
    $brush.style.width = (pctR - pctL) + '%';
    $dimLeft.style.width = pctL + '%';
    $dimRight.style.width = (100 - pctR) + '%';
}

function initBrush() {
    let dragging = null; // 'move' | 'left' | 'right'
    let startX = 0, origL = 0, origR = 0;
    const wrapperRect = () => $ribbonWrapper.getBoundingClientRect();

    function toFrac(clientX) {
        const rect = wrapperRect();
        return Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    }

    // Handles
    $brush.querySelector('.brush-handle-left').addEventListener('pointerdown', e => {
        e.stopPropagation(); e.preventDefault();
        dragging = 'left'; startX = e.clientX; origL = brushLeft; origR = brushRight;
        document.addEventListener('pointermove', onMove);
        document.addEventListener('pointerup', onUp);
    });
    $brush.querySelector('.brush-handle-right').addEventListener('pointerdown', e => {
        e.stopPropagation(); e.preventDefault();
        dragging = 'right'; startX = e.clientX; origL = brushLeft; origR = brushRight;
        document.addEventListener('pointermove', onMove);
        document.addEventListener('pointerup', onUp);
    });
    // Middle drag
    $brush.addEventListener('pointerdown', e => {
        if (dragging) return;
        e.preventDefault();
        dragging = 'move'; startX = e.clientX; origL = brushLeft; origR = brushRight;
        document.addEventListener('pointermove', onMove);
        document.addEventListener('pointerup', onUp);
    });

    function onMove(e) {
        const rect = wrapperRect();
        const dx = (e.clientX - startX) / rect.width;
        if (dragging === 'left') {
            brushLeft = Math.max(0, Math.min(origL + dx, brushRight - MIN_BRUSH_FRAC));
        } else if (dragging === 'right') {
            brushRight = Math.max(brushLeft + MIN_BRUSH_FRAC, Math.min(1, origR + dx));
        } else if (dragging === 'move') {
            const span = origR - origL;
            let newL = origL + dx, newR = origR + dx;
            if (newL < 0) { newL = 0; newR = span; }
            if (newR > 1) { newR = 1; newL = 1 - span; }
            brushLeft = newL; brushRight = newR;
        }
        updateBrushDOM();
        debouncedSwimlane();
    }

    function onUp() {
        dragging = null;
        document.removeEventListener('pointermove', onMove);
        document.removeEventListener('pointerup', onUp);
        renderSwimlane();
    }

    // Double-click to reset
    $ribbonWrapper.addEventListener('dblclick', () => {
        brushLeft = 0; brushRight = 1;
        updateBrushDOM(); renderSwimlane();
    });

    // Click outside brush to center on click
    $ribbonWrapper.addEventListener('pointerdown', e => {
        if (e.target === $brush || $brush.contains(e.target)) return;
        const frac = toFrac(e.clientX);
        const span = brushRight - brushLeft;
        let newL = frac - span / 2, newR = frac + span / 2;
        if (newL < 0) { newL = 0; newR = span; }
        if (newR > 1) { newR = 1; newL = 1 - span; }
        brushLeft = newL; brushRight = newR;
        updateBrushDOM(); renderSwimlane();
    });

    // Mouse wheel zoom on swimlane or ribbon
    function wheelZoom(e) {
        e.preventDefault();
        const rect = wrapperRect();
        const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
        const span = brushRight - brushLeft;
        const factor = e.deltaY > 0 ? 1.15 : 0.87;
        let newSpan = Math.max(MIN_BRUSH_FRAC, Math.min(1, span * factor));
        const center = brushLeft + (frac - brushLeft) / (1); // keep cursor anchored
        let newL = frac - (frac - brushLeft) * (newSpan / span);
        let newR = newL + newSpan;
        if (newL < 0) { newL = 0; newR = newSpan; }
        if (newR > 1) { newR = 1; newL = 1 - newSpan; }
        brushLeft = newL; brushRight = newR;
        updateBrushDOM(); debouncedSwimlane();
    }
    $ribbonWrapper.addEventListener('wheel', wheelZoom, { passive: false });
    $('swimlane-bars').addEventListener('wheel', e => {
        if (e.ctrlKey || e.metaKey) return; // let browser handle pinch
        wheelZoom(e);
    }, { passive: false });
}

let swimlaneDebounce = null;
function debouncedSwimlane() {
    clearTimeout(swimlaneDebounce);
    swimlaneDebounce = setTimeout(renderSwimlane, 30);
}

// === SWIMLANE ===

/** Build a flat list of render rows from hierarchical activities. */
function buildRenderRows(activities, viewStartMin, viewEndMin) {
    const rows = [];
    for (const act of activities) {
        const visSegs = act.segments.filter(seg => {
            const s = timeToMinutes(parseTime(seg.start_time));
            const e = seg.end_time ? timeToMinutes(parseTime(seg.end_time)) : s + 1;
            return e > viewStartMin && s < viewEndMin;
        });
        if (visSegs.length === 0) continue;

        const hasChildren = act.children && act.children.length > 0;
        const isExpanded = hasChildren && expandedIds.has(act.id);

        rows.push({
            type: 'parent',
            act,
            visibleSegments: visSegs,
            hasChildren,
            isExpanded,
        });

        if (isExpanded) {
            for (const child of act.children) {
                const childVisSegs = child.segments.filter(seg => {
                    const s = timeToMinutes(parseTime(seg.start_time));
                    const e = seg.end_time ? timeToMinutes(parseTime(seg.end_time)) : s + 1;
                    return e > viewStartMin && s < viewEndMin;
                });
                if (childVisSegs.length > 0) {
                    rows.push({
                        type: 'child',
                        act: child,
                        parentAct: act,
                        visibleSegments: childVisSegs,
                        hasChildren: false,
                        isExpanded: false,
                    });
                }
            }
        }
    }
    return rows;
}

function renderSwimlane() {
    if (!timelineData || !timelineData.activities.length) { clearSwimlane(); return; }
    const { time_range, activities } = timelineData;
    const rangeStartMin = parseHHMM(time_range.start);
    const rangeEndMin = parseHHMM(time_range.end);
    const totalRangeMin = rangeEndMin - rangeStartMin || 1;

    // Brush selects a sub-range
    const viewStartMin = rangeStartMin + brushLeft * totalRangeMin;
    const viewEndMin = rangeStartMin + brushRight * totalRangeMin;
    const viewSpanMin = viewEndMin - viewStartMin || 1;

    // Build flat render rows with expand/collapse
    const renderRows = buildRenderRows(activities, viewStartMin, viewEndMin);
    const totalRows = renderRows.length;

    // Time axis
    renderSwimlaneTimeAxis(viewStartMin, viewEndMin, viewSpanMin);

    // Labels
    $swimlaneLabels.innerHTML = '';
    const labelsInner = document.createElement('div');
    labelsInner.style.height = (totalRows * ROW_HEIGHT) + 'px';
    for (const rr of renderRows) {
        const row = document.createElement('div');
        row.className = 'label-row' + (rr.type === 'child' ? ' child-row' : '');
        row.title = rr.act.label;
        row.dataset.actId = rr.act.id;

        let chevronHtml = '';
        if (rr.hasChildren) {
            const cls = rr.isExpanded ? 'label-chevron expanded' : 'label-chevron';
            chevronHtml = `<span class="${cls}" data-parent-id="${esc(rr.act.id)}">&#9654;</span>`;
        } else if (rr.type === 'parent') {
            // No children — spacer to keep alignment
            chevronHtml = '<span class="label-chevron"></span>';
        }

        row.innerHTML = chevronHtml +
            `<span class="label-dot" style="background:${esc(segColor(rr.act.category))}"></span>` +
            `<span class="label-text">${esc(rr.act.label)}</span>` +
            `<span class="label-dur">${formatDuration(rr.act.total_duration_seconds)}</span>`;
        labelsInner.appendChild(row);
    }
    $swimlaneLabels.appendChild(labelsInner);

    // Bars
    $swimlaneBars.innerHTML = '';
    const barsInner = document.createElement('div');
    barsInner.style.position = 'relative';
    barsInner.style.height = (totalRows * ROW_HEIGHT) + 'px';
    barsInner.style.width = '100%';

    // Grid lines
    const tickInterval = pickTickInterval(viewSpanMin);
    const firstTick = Math.ceil(viewStartMin / tickInterval) * tickInterval;
    for (let m = firstTick; m <= viewEndMin; m += tickInterval) {
        const pct = ((m - viewStartMin) / viewSpanMin) * 100;
        const line = document.createElement('div');
        line.className = 'bar-gridline';
        line.style.left = pct + '%';
        line.style.height = (totalRows * ROW_HEIGHT) + 'px';
        barsInner.appendChild(line);
    }

    // Segment bars
    renderRows.forEach((rr, rowIdx) => {
        const rowDiv = document.createElement('div');
        rowDiv.className = 'bar-row';
        for (const seg of rr.visibleSegments) {
            const s = timeToMinutes(parseTime(seg.start_time));
            const e = seg.end_time ? timeToMinutes(parseTime(seg.end_time)) : s + 1;
            const clampedS = Math.max(s, viewStartMin);
            const clampedE = Math.min(e, viewEndMin);
            const leftPct = ((clampedS - viewStartMin) / viewSpanMin) * 100;
            const widthPct = ((clampedE - clampedS) / viewSpanMin) * 100;
            const bar = document.createElement('div');
            bar.className = 'segment-bar' + (rr.act.id === selectedActivityId ? ' selected' : '');
            bar.style.left = leftPct + '%';
            bar.style.width = Math.max(widthPct, 0.3) + '%';
            bar.style.background = segColor(rr.act.category);
            bar.dataset.actId = rr.act.id;
            bar.dataset.segId = seg.id;
            bar.dataset.tip = `${esc(rr.act.label)}\n${formatTime(seg.start_time)}–${seg.end_time ? formatTime(seg.end_time) : 'ongoing'}`;
            rowDiv.appendChild(bar);
        }
        rowDiv.style.top = (rowIdx * ROW_HEIGHT) + 'px';
        rowDiv.style.position = 'absolute';
        rowDiv.style.width = '100%';
        barsInner.appendChild(rowDiv);
    });

    // Now line
    const now = new Date();
    const todayStr = now.toISOString().slice(0, 10);
    if (currentDate === todayStr) {
        const nowMin = now.getHours() * 60 + now.getMinutes();
        if (nowMin >= viewStartMin && nowMin <= viewEndMin) {
            const pct = ((nowMin - viewStartMin) / viewSpanMin) * 100;
            const nowLine = document.createElement('div');
            nowLine.className = 'now-line';
            nowLine.style.left = pct + '%';
            nowLine.style.height = (totalRows * ROW_HEIGHT) + 'px';
            barsInner.appendChild(nowLine);
            const dot = document.createElement('div');
            dot.className = 'now-dot';
            dot.style.left = pct + '%';
            dot.style.top = '0';
            barsInner.appendChild(dot);
        }
    }

    $swimlaneBars.appendChild(barsInner);

    // Scroll sync (bidirectional)
    let syncing = false;
    $swimlaneBars.onscroll = () => {
        if (syncing) return;
        syncing = true;
        $swimlaneTimeAxis.scrollLeft = $swimlaneBars.scrollLeft;
        $swimlaneLabels.scrollTop = $swimlaneBars.scrollTop;
        syncing = false;
    };
    $swimlaneLabels.onscroll = () => {
        if (syncing) return;
        syncing = true;
        $swimlaneBars.scrollTop = $swimlaneLabels.scrollTop;
        syncing = false;
    };
}

function renderSwimlaneTimeAxis(startMin, endMin, spanMin) {
    $swimlaneTimeAxis.innerHTML = '';
    const interval = pickTickInterval(spanMin);
    const firstTick = Math.ceil(startMin / interval) * interval;
    const container = document.createElement('div');
    container.style.position = 'relative';
    container.style.height = '100%';
    for (let m = firstTick; m <= endMin; m += interval) {
        const pct = ((m - startMin) / spanMin) * 100;
        const tick = document.createElement('div');
        tick.className = 'tick';
        tick.style.left = pct + '%';
        container.appendChild(tick);
        const label = document.createElement('span');
        label.className = 'tick-label';
        label.style.left = pct + '%';
        label.textContent = formatHHMM(m);
        container.appendChild(label);
    }
    $swimlaneTimeAxis.appendChild(container);
}

function pickTickInterval(spanMin) {
    if (spanMin > 600) return 60;
    if (spanMin > 240) return 30;
    if (spanMin > 90) return 15;
    if (spanMin > 30) return 5;
    return 1;
}

function clearSwimlane() {
    $swimlaneLabels.innerHTML = '';
    $swimlaneBars.innerHTML = '';
    $swimlaneTimeAxis.innerHTML = '';
}

function updateNowLine() {
    clearInterval(nowTimer);
    nowTimer = setInterval(() => {
        if (currentDate === new Date().toISOString().slice(0, 10)) renderSwimlane();
    }, 60000);
}

// === Detail Panel ===
function findActivity(activityId) {
    if (!timelineData) return null;
    for (const a of timelineData.activities) {
        if (a.id === activityId) return a;
        if (a.children) {
            const child = a.children.find(c => c.id === activityId);
            if (child) return child;
        }
    }
    return null;
}

function showDetail(activityId) {
    if (!timelineData) return;
    const act = findActivity(activityId);
    if (!act) return;
    selectedActivityId = activityId;
    highlightSelected();

    $detailTitle.textContent = act.label;
    let html = `<div class="detail-row"><span class="detail-label">App:</span> ${esc(act.app_name)} &middot; ${esc(act.category)}</div>`;

    // Time periods
    const periods = act.segments.map(s =>
        formatTime(s.start_time) + '–' + (s.end_time ? formatTime(s.end_time) : 'ongoing')
    ).join(', ');
    html += `<div class="detail-row"><span class="detail-label">Visited:</span> ${esc(periods)} &middot; Total: ${formatDuration(act.total_duration_seconds)}</div>`;

    // Extraction
    if (act.extraction) {
        const ext = act.extraction;
        html += `<div class="detail-row"><span class="detail-label">Content:</span> ${esc(ext.content_type)} &middot; ${esc(ext.extraction_status)}</div>`;
        if (ext.body) {
            const preview = ext.body.length > 500 ? ext.body.slice(0, 500) + '...' : ext.body;
            html += `<div class="detail-body">${esc(preview)}</div>`;
        }
        if (ext.metadata_json) {
            try {
                const meta = JSON.parse(ext.metadata_json);
                if (meta.project) html += `<div class="detail-row"><span class="detail-label">Project:</span> ${esc(meta.project)}</div>`;
                if (meta.language) html += `<div class="detail-row"><span class="detail-label">Language:</span> ${esc(meta.language)}</div>`;
                if (meta.url) html += `<div class="detail-row"><span class="detail-label">URL:</span> ${esc(meta.url)}</div>`;
            } catch (_) {}
        }
    }

    $detailContent.innerHTML = html;
    $detailPanel.classList.remove('hidden');
}

function closeDetail() {
    $detailPanel.classList.add('hidden');
    selectedActivityId = null;
    highlightSelected();
}

function highlightSelected() {
    document.querySelectorAll('.segment-bar.selected').forEach(el => el.classList.remove('selected'));
    if (selectedActivityId) {
        document.querySelectorAll(`.segment-bar[data-act-id="${CSS.escape(selectedActivityId)}"]`)
            .forEach(el => el.classList.add('selected'));
    }
}

// === Search ===
function doSearch(query) {
    if (!query.trim()) { exitSearch(); return; }
    searchMode = true;
    $searchResults.classList.remove('hidden');
    $searchClear.classList.remove('hidden');
    apiFetch(`/api/search?q=${encodeURIComponent(query)}`).then(data => {
        const results = data.results || [];
        $searchResultsHeader.innerHTML =
            `<span>${results.length} result${results.length !== 1 ? 's' : ''} for "${esc(query)}"</span>` +
            `<button onclick="document.getElementById('search-input').value=''; document.getElementById('search-clear').classList.add('hidden');">Clear</button>`;
        $searchResultsList.innerHTML = '';
        for (const r of results) {
            const item = document.createElement('div');
            item.className = 'search-result-item';
            item.innerHTML = `<div class="sr-title">${esc(r.window_title || r.app_name)}</div>` +
                `<div class="sr-meta">${esc(r.app_name)} &middot; ${formatTime(r.start_time)} &middot; ${esc(r.url || '')}</div>`;
            item.onclick = () => {
                const d = r.start_time.slice(0, 10);
                exitSearch();
                $searchInput.value = '';
                fetchTimeline(d);
            };
            $searchResultsList.appendChild(item);
        }
    }).catch(() => showError('Search failed'));
}

function exitSearch() {
    searchMode = false;
    $searchResults.classList.add('hidden');
    $searchClear.classList.add('hidden');
}

// === Date nav ===
function navigateDate(offset) {
    const d = new Date(currentDate + 'T12:00:00');
    d.setDate(d.getDate() + offset);
    fetchTimeline(d.toISOString().slice(0, 10));
}

function toggleDateDropdown() {
    if (!$dateDropdown.classList.contains('hidden')) {
        $dateDropdown.classList.add('hidden'); return;
    }
    $dateList.innerHTML = '';
    for (const d of availableDates) {
        const li = document.createElement('li');
        li.textContent = d;
        li.onclick = () => { $dateDropdown.classList.add('hidden'); fetchTimeline(d); };
        $dateList.appendChild(li);
    }
    const rect = $dateDisplay.getBoundingClientRect();
    $dateDropdown.style.top = (rect.bottom + 4) + 'px';
    $dateDropdown.style.right = (window.innerWidth - rect.right) + 'px';
    $dateDropdown.classList.remove('hidden');
}

// === Tooltip ===
function showTooltip(e, text) {
    $tooltip.innerHTML = text;
    $tooltip.classList.remove('hidden');
    const x = Math.min(e.clientX + 12, window.innerWidth - $tooltip.offsetWidth - 8);
    const y = Math.max(e.clientY - $tooltip.offsetHeight - 8, 4);
    $tooltip.style.left = x + 'px';
    $tooltip.style.top = y + 'px';
}
function hideTooltip() { $tooltip.classList.add('hidden'); }

// === Events ===
function setGroupBy(mode) {
    groupBy = mode;
    $('view-app').classList.toggle('active', mode === 'app');
    $('view-domain').classList.toggle('active', mode === 'domain');
    fetchTimeline(currentDate);
}

function setupEvents() {
    initBrush();
    $datePrev.onclick = () => navigateDate(-1);
    $dateNext.onclick = () => navigateDate(1);
    $dateDisplay.onclick = toggleDateDropdown;
    $detailClose.onclick = closeDetail;
    $errorDismiss.onclick = () => $errorBanner.classList.add('hidden');

    // View toggle
    $('view-app').onclick = () => setGroupBy('app');
    $('view-domain').onclick = () => setGroupBy('domain');

    $searchInput.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        const q = $searchInput.value;
        if (!q.trim()) { exitSearch(); return; }
        $searchClear.classList.remove('hidden');
        debounceTimer = setTimeout(() => doSearch(q), 300);
    });
    $searchClear.onclick = () => { $searchInput.value = ''; exitSearch(); };

    // Click on bar or label
    $swimlaneBars.addEventListener('click', e => {
        const bar = e.target.closest('.segment-bar');
        if (bar) showDetail(bar.dataset.actId);
    });
    $swimlaneLabels.addEventListener('click', e => {
        // Check if chevron was clicked (or the label row of a parent with children)
        const chevron = e.target.closest('.label-chevron');
        const row = e.target.closest('.label-row');
        if (!row) return;
        const actId = row.dataset.actId;

        // If this row has a chevron with a parent-id, toggle expand/collapse
        const chevronEl = row.querySelector('.label-chevron[data-parent-id]');
        if (chevronEl) {
            if (expandedIds.has(actId)) {
                expandedIds.delete(actId);
            } else {
                expandedIds.add(actId);
            }
            renderSwimlane();
            return;
        }

        // Otherwise show detail
        showDetail(actId);
    });

    // Tooltip on hover
    $swimlaneBars.addEventListener('mousemove', e => {
        const bar = e.target.closest('.segment-bar');
        if (bar && bar.dataset.tip) showTooltip(e, bar.dataset.tip);
        else hideTooltip();
    });
    $swimlaneBars.addEventListener('mouseleave', hideTooltip);

    // Ribbon tooltip
    $ribbonCanvas.addEventListener('mousemove', e => {
        if (!timelineData || !flatSegments.length) return;
        const rect = $ribbonWrapper.getBoundingClientRect();
        const frac = (e.clientX - rect.left) / rect.width;
        const { time_range } = timelineData;
        const startMin = parseHHMM(time_range.start);
        const endMin = parseHHMM(time_range.end);
        const hoverMin = startMin + frac * (endMin - startMin);
        const seg = flatSegments.find(s => {
            const sm = timeToMinutes(parseTime(s.start_time));
            const em = s.end_time ? timeToMinutes(parseTime(s.end_time)) : sm + 1;
            return hoverMin >= sm && hoverMin < em;
        });
        if (seg) {
            showTooltip(e, `${esc(seg.label)}\n${formatTime(seg.start_time)}–${seg.end_time ? formatTime(seg.end_time) : '?'}`);
        } else { hideTooltip(); }
    });
    $ribbonCanvas.addEventListener('mouseleave', hideTooltip);

    // Keyboard
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') { closeDetail(); exitSearch(); $dateDropdown.classList.add('hidden'); }
        if ((e.metaKey || e.ctrlKey) && e.key === 'k') { e.preventDefault(); $searchInput.focus(); }
        if (!e.target.matches('input') && e.key === 'ArrowLeft') navigateDate(-1);
        if (!e.target.matches('input') && e.key === 'ArrowRight') navigateDate(1);
    });

    // Close dropdown on outside click
    document.addEventListener('click', e => {
        if (!$dateDropdown.contains(e.target) && e.target !== $dateDisplay)
            $dateDropdown.classList.add('hidden');
    });

    // Resize
    let resizeTimer;
    window.addEventListener('resize', () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => { if (timelineData) renderAll(); }, 100);
    });
}

})();
