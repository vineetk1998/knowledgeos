// KnowledgeOS Timeline UI — Swimlane / Gantt-style
// Vanilla JavaScript, no frameworks

(function () {
    'use strict';

    // =========================================================================
    // Config
    // =========================================================================
    const PIXELS_PER_MINUTE = 2;   // 120px per hour
    const MIN_BAR_WIDTH = 4;
    const ROW_HEIGHT = 40;         // must match CSS --row-height

    // =========================================================================
    // State
    // =========================================================================
    let currentDate = new Date().toISOString().slice(0, 10);
    let timelineData = null;       // full response from /api/timeline
    let selectedActivityId = null;
    let availableDates = [];
    let searchMode = false;
    let debounceTimer = null;
    let nowLineTimer = null;

    // =========================================================================
    // DOM refs (set in init)
    // =========================================================================
    let $header, $searchInput, $searchClear;
    let $datePrev, $dateNext, $dateDisplay;
    let $dateDropdown, $dateList;
    let $timelineContainer, $timelineCorner, $timeAxis, $activityLabels, $swimlaneArea;
    let $searchResults, $searchResultsHeader, $searchResultsList;
    let $loading, $emptyState, $errorBanner, $errorMessage, $errorDismiss;
    let $detailPanel, $detailTitle, $detailContent, $detailClose;

    // =========================================================================
    // Init
    // =========================================================================
    document.addEventListener('DOMContentLoaded', function () {
        cacheDOMRefs();
        setupEventListeners();
        updateDateDisplay();
        fetchDates();
        fetchTimeline(currentDate);
    });

    function cacheDOMRefs() {
        $header = document.getElementById('header');
        $searchInput = document.getElementById('search-input');
        $searchClear = document.getElementById('search-clear');
        $datePrev = document.getElementById('date-prev');
        $dateNext = document.getElementById('date-next');
        $dateDisplay = document.getElementById('date-display');
        $dateDropdown = document.getElementById('date-dropdown');
        $dateList = document.getElementById('date-list');
        $timelineContainer = document.getElementById('timeline-container');
        $timelineCorner = document.getElementById('timeline-corner');
        $timeAxis = document.getElementById('time-axis');
        $activityLabels = document.getElementById('activity-labels');
        $swimlaneArea = document.getElementById('swimlane-area');
        $searchResults = document.getElementById('search-results');
        $searchResultsHeader = document.getElementById('search-results-header');
        $searchResultsList = document.getElementById('search-results-list');
        $loading = document.getElementById('loading');
        $emptyState = document.getElementById('empty-state');
        $errorBanner = document.getElementById('error-banner');
        $errorMessage = document.getElementById('error-message');
        $errorDismiss = document.getElementById('error-dismiss');
        $detailPanel = document.getElementById('detail-panel');
        $detailTitle = document.getElementById('detail-title');
        $detailContent = document.getElementById('detail-content');
        $detailClose = document.getElementById('detail-close');
    }

    // =========================================================================
    // Event listeners
    // =========================================================================
    function setupEventListeners() {
        $datePrev.addEventListener('click', function () { navigateDate(-1); });
        $dateNext.addEventListener('click', function () { navigateDate(1); });
        $dateDisplay.addEventListener('click', toggleDateDropdown);
        $detailClose.addEventListener('click', closeDetail);
        $searchInput.addEventListener('input', handleSearchInput);
        $searchClear.addEventListener('click', clearSearch);
        $errorDismiss.addEventListener('click', hideError);

        // Close dropdown on outside click
        document.addEventListener('click', function (e) {
            if (!$dateDropdown.classList.contains('hidden') &&
                !$dateDropdown.contains(e.target) &&
                e.target !== $dateDisplay) {
                closeDateDropdown();
            }
        });

        // Keyboard shortcuts
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                if (!$detailPanel.classList.contains('hidden')) {
                    closeDetail();
                } else if (!$dateDropdown.classList.contains('hidden')) {
                    closeDateDropdown();
                } else if ($searchInput.value) {
                    clearSearch();
                }
            }
            // Ctrl/Cmd+K focuses search
            if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
                e.preventDefault();
                $searchInput.focus();
                $searchInput.select();
            }
            // Arrow keys navigate dates (only when search not focused)
            if (document.activeElement !== $searchInput && !searchMode) {
                if (e.key === 'ArrowLeft') navigateDate(-1);
                if (e.key === 'ArrowRight') navigateDate(1);
            }
        });
    }

    // =========================================================================
    // API
    // =========================================================================
    async function apiFetch(url) {
        var resp = await fetch(url);
        if (!resp.ok) {
            throw new Error('API error: ' + resp.status + ' ' + resp.statusText);
        }
        return resp.json();
    }

    async function fetchDates() {
        try {
            var data = await apiFetch('/api/dates');
            availableDates = data.dates || [];
        } catch (err) {
            // Non-critical: date dropdown just won't have entries
            availableDates = [];
        }
    }

    async function fetchTimeline(date) {
        showLoading(true);
        hideError();
        closeDetail();
        exitSearchMode();

        try {
            var data = await apiFetch('/api/timeline?date=' + encodeURIComponent(date));
            timelineData = data;
        } catch (err) {
            showError('Could not load timeline: ' + err.message);
            timelineData = null;
        }

        showLoading(false);
        renderTimeline();
    }

    async function fetchSegmentDetail(id) {
        try {
            var data = await apiFetch('/api/segments/' + id);
            return data.segment || data;
        } catch (err) {
            showError('Could not load detail: ' + err.message);
            return null;
        }
    }

    async function fetchSearch(query) {
        showLoading(true);
        hideError();
        closeDetail();

        try {
            var data = await apiFetch('/api/search?q=' + encodeURIComponent(query));
            return data.results || [];
        } catch (err) {
            showError('Search failed: ' + err.message);
            return [];
        } finally {
            showLoading(false);
        }
    }

    // =========================================================================
    // Rendering — Timeline
    // =========================================================================
    function renderTimeline() {
        clearNowLineTimer();

        if (!timelineData || !timelineData.activities || timelineData.activities.length === 0) {
            $timeAxis.innerHTML = '';
            $activityLabels.innerHTML = '';
            $swimlaneArea.innerHTML = '';
            showEmpty(true);
            return;
        }

        showEmpty(false);

        var activities = timelineData.activities;
        var timeRange = timelineData.time_range;
        var startMin = parseTimeToMinutes(timeRange.start);
        var endMin = parseTimeToMinutes(timeRange.end);

        // Add small padding: round start down to previous hour, end up to next hour
        startMin = Math.floor(startMin / 60) * 60;
        endMin = Math.ceil(endMin / 60) * 60;

        var totalMinutes = endMin - startMin;
        var totalWidth = totalMinutes * PIXELS_PER_MINUTE;

        renderTimeAxis(startMin, endMin, totalWidth);
        renderActivityLabels(activities);
        renderSwimlaneBars(activities, startMin, totalWidth);
        setupScrollSync();
        scheduleNowLine(startMin, totalWidth);
    }

    // --- Time axis ---
    function renderTimeAxis(startMin, endMin, totalWidth) {
        var inner = document.createElement('div');
        inner.className = 'time-axis-inner';
        inner.style.width = totalWidth + 'px';

        // Hour start (round startMin up to next hour boundary if needed)
        var firstHour = Math.ceil(startMin / 60) * 60;

        for (var m = firstHour; m <= endMin; m += 15) {
            var px = (m - startMin) * PIXELS_PER_MINUTE;
            var isHour = (m % 60 === 0);

            // Tick mark
            var tick = document.createElement('div');
            tick.className = 'time-axis-tick' + (isHour ? ' time-axis-tick--major' : ' time-axis-tick--minor');
            tick.style.left = px + 'px';
            inner.appendChild(tick);

            // Hour label
            if (isHour) {
                var label = document.createElement('div');
                label.className = 'time-axis-label';
                label.style.left = px + 'px';
                label.textContent = formatHourMinute(m);
                inner.appendChild(label);
            }
        }

        // Now marker (if viewing today)
        if (isToday(currentDate)) {
            var now = new Date();
            var nowMin = now.getHours() * 60 + now.getMinutes();
            if (nowMin >= startMin && nowMin <= endMin) {
                var marker = document.createElement('div');
                marker.className = 'now-marker';
                marker.id = 'now-marker';
                marker.style.left = ((nowMin - startMin) * PIXELS_PER_MINUTE) + 'px';
                inner.appendChild(marker);
            }
        }

        $timeAxis.innerHTML = '';
        $timeAxis.appendChild(inner);
    }

    // --- Activity labels ---
    function renderActivityLabels(activities) {
        var container = document.createElement('div');
        container.className = 'labels-inner';
        container.style.height = (activities.length * ROW_HEIGHT) + 'px';

        activities.forEach(function (act, idx) {
            var row = document.createElement('div');
            row.className = 'activity-label';
            if (act.id === selectedActivityId) row.classList.add('selected');
            row.dataset.actId = act.id;

            // Color dot
            var dot = document.createElement('span');
            dot.className = 'label-dot';
            if (act.category === 'idle') {
                dot.classList.add('label-dot--idle');
            } else {
                dot.style.background = getCategoryColorRaw(act.category);
            }
            row.appendChild(dot);

            // Label text
            var text = document.createElement('span');
            text.className = 'label-text';
            text.textContent = act.label || act.app_name || 'Unknown';
            text.title = act.label || act.app_name || '';
            row.appendChild(text);

            // Duration
            var dur = document.createElement('span');
            dur.className = 'label-duration';
            dur.textContent = formatDuration(act.total_duration_seconds);
            row.appendChild(dur);

            row.addEventListener('click', function () {
                selectActivity(act);
            });

            container.appendChild(row);
        });

        $activityLabels.innerHTML = '';
        $activityLabels.appendChild(container);
    }

    // --- Swimlane bars ---
    function renderSwimlaneBars(activities, startMin, totalWidth) {
        var inner = document.createElement('div');
        inner.className = 'swimlane-inner';
        inner.style.width = totalWidth + 'px';
        inner.style.height = (activities.length * ROW_HEIGHT) + 'px';

        // Grid lines
        var firstHour = Math.ceil(startMin / 60) * 60;
        var endMin = startMin + totalWidth / PIXELS_PER_MINUTE;

        for (var m = firstHour; m <= endMin; m += 15) {
            var px = (m - startMin) * PIXELS_PER_MINUTE;
            var isHour = (m % 60 === 0);
            var line = document.createElement('div');
            line.className = 'grid-line' + (isHour ? ' grid-line--major' : ' grid-line--minor');
            line.style.left = px + 'px';
            inner.appendChild(line);
        }

        // Rows + bars
        activities.forEach(function (act, rowIdx) {
            var row = document.createElement('div');
            row.className = 'swimlane-row' + (rowIdx % 2 === 1 ? ' swimlane-row--even' : '');
            row.style.top = (rowIdx * ROW_HEIGHT) + 'px';

            var color = getCategoryColorRaw(act.category);

            (act.segments || []).forEach(function (seg) {
                var segStartMin = segmentStartMinutes(seg);
                var segDurMin = segmentDurationMinutes(seg);

                var left = (segStartMin - startMin) * PIXELS_PER_MINUTE;
                var width = Math.max(MIN_BAR_WIDTH, segDurMin * PIXELS_PER_MINUTE);

                var bar = document.createElement('div');
                bar.className = 'segment-bar';
                if (act.category === 'idle') bar.classList.add('segment-bar--idle');
                if (act.id === selectedActivityId) bar.classList.add('selected');
                bar.style.left = left + 'px';
                bar.style.width = width + 'px';
                bar.style.background = color;
                bar.dataset.actId = act.id;
                bar.dataset.segId = seg.id;

                // Tooltip
                var tooltip = formatTimeRange(seg.start_time, seg.end_time);
                var durText = formatDuration(segDurMin * 60);
                bar.setAttribute('data-tooltip', tooltip + '  (' + durText + ')');

                bar.addEventListener('click', function (e) {
                    e.stopPropagation();
                    selectActivity(act);
                });

                row.appendChild(bar);
            });

            inner.appendChild(row);
        });

        // Now line (if viewing today)
        if (isToday(currentDate)) {
            var now = new Date();
            var nowMin = now.getHours() * 60 + now.getMinutes();
            if (nowMin >= startMin && nowMin <= endMin) {
                var nowLine = document.createElement('div');
                nowLine.className = 'now-line';
                nowLine.id = 'now-line';
                nowLine.style.left = ((nowMin - startMin) * PIXELS_PER_MINUTE) + 'px';
                inner.appendChild(nowLine);
            }
        }

        $swimlaneArea.innerHTML = '';
        $swimlaneArea.appendChild(inner);
    }

    // --- Scroll sync ---
    function setupScrollSync() {
        // Remove old listener by replacing the node reference
        // (we only need one listener; re-rendering replaces content anyway)
        $swimlaneArea.onscroll = function () {
            $timeAxis.scrollLeft = $swimlaneArea.scrollLeft;
            $activityLabels.scrollTop = $swimlaneArea.scrollTop;
        };
    }

    // --- Now line auto-update ---
    function scheduleNowLine(startMin, totalWidth) {
        if (!isToday(currentDate)) return;

        nowLineTimer = setInterval(function () {
            var now = new Date();
            var nowMin = now.getHours() * 60 + now.getMinutes();
            var endMin = startMin + totalWidth / PIXELS_PER_MINUTE;
            var px = (nowMin - startMin) * PIXELS_PER_MINUTE;

            var line = document.getElementById('now-line');
            var marker = document.getElementById('now-marker');

            if (nowMin >= startMin && nowMin <= endMin) {
                if (line) line.style.left = px + 'px';
                if (marker) marker.style.left = px + 'px';
            } else {
                if (line) line.remove();
                if (marker) marker.remove();
            }
        }, 60000); // update every minute
    }

    function clearNowLineTimer() {
        if (nowLineTimer) {
            clearInterval(nowLineTimer);
            nowLineTimer = null;
        }
    }

    // =========================================================================
    // Rendering — Detail panel
    // =========================================================================
    function selectActivity(activity) {
        selectedActivityId = activity.id;

        // Update label selection
        document.querySelectorAll('.activity-label').forEach(function (el) {
            el.classList.toggle('selected', el.dataset.actId === activity.id);
        });

        // Update bar selection
        document.querySelectorAll('.segment-bar').forEach(function (el) {
            el.classList.toggle('selected', el.dataset.actId === activity.id);
        });

        showDetail(activity);
    }

    function showDetail(activity) {
        var color = getCategoryColorRaw(activity.category);
        $detailTitle.textContent = activity.label || activity.app_name || 'Unknown';
        $detailTitle.style.color = color;

        var html = '<div class="detail-meta">';

        // App name
        html += detailMetaItem('App', escapeHtml(activity.app_name || ''));

        // Category
        html += detailMetaItem('Category', escapeHtml(activity.category || ''));

        // Total duration
        html += detailMetaItem('Total', formatDuration(activity.total_duration_seconds));

        // Segment count
        var segCount = (activity.segments || []).length;
        html += detailMetaItem('Segments', segCount + '');

        html += '</div>';

        // List of time periods
        if (activity.segments && activity.segments.length > 0) {
            html += '<div class="detail-segments-list">';
            html += '<strong style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.05em;">Visited:</strong> ';
            var periods = activity.segments.map(function (seg) {
                return formatTimeRange(seg.start_time, seg.end_time);
            });
            html += escapeHtml(periods.join(', '));
            html += '</div>';
        }

        // Extraction content
        if (activity.extraction) {
            var ext = activity.extraction;
            html += '<div class="detail-extraction">';
            html += '<div class="detail-extraction-header">';
            html += '<span class="detail-extraction-type">' + escapeHtml(ext.content_type || 'content') + '</span>';
            html += '</div>';

            if (ext.title) {
                html += '<p style="margin-bottom:0.4rem;font-weight:500;font-size:0.85rem;">' + escapeHtml(ext.title) + '</p>';
            }

            // Body content based on type
            var bodyText = '';
            if (ext.content_type === 'ide_context' && ext.metadata_json) {
                try {
                    var meta = typeof ext.metadata_json === 'string' ? JSON.parse(ext.metadata_json) : ext.metadata_json;
                    var parts = [];
                    if (meta.file) parts.push('File: ' + meta.file);
                    if (meta.project) parts.push('Project: ' + meta.project);
                    if (meta.language) parts.push('Language: ' + meta.language);
                    bodyText = parts.join('\n');
                } catch (e) {
                    bodyText = ext.body || '';
                }
            } else if (ext.content_type === 'transcript') {
                bodyText = 'YouTube Transcript\n\n' + (ext.body || '').slice(0, 500);
            } else if (ext.content_type === 'ocr') {
                bodyText = (ext.body || '').slice(0, 500);
            } else {
                bodyText = (ext.body || '').slice(0, 500);
            }

            if (bodyText) {
                html += '<div class="detail-extraction-body">' + escapeHtml(bodyText) + '</div>';
            }

            html += '</div>';
        }

        $detailContent.innerHTML = html;
        $detailPanel.classList.remove('hidden');
        document.body.classList.add('detail-open');
    }

    function closeDetail() {
        selectedActivityId = null;
        $detailPanel.classList.add('hidden');
        document.body.classList.remove('detail-open');

        document.querySelectorAll('.activity-label.selected').forEach(function (el) {
            el.classList.remove('selected');
        });
        document.querySelectorAll('.segment-bar.selected').forEach(function (el) {
            el.classList.remove('selected');
        });
    }

    function detailMetaItem(label, value) {
        return '<div class="detail-meta-item">' +
            '<span class="detail-meta-label">' + escapeHtml(label) + '</span>' +
            '<span class="detail-meta-value">' + value + '</span>' +
            '</div>';
    }

    // =========================================================================
    // Search
    // =========================================================================
    function handleSearchInput() {
        var query = $searchInput.value.trim();
        $searchClear.classList.toggle('hidden', query.length === 0);

        clearTimeout(debounceTimer);

        if (query.length === 0) {
            if (searchMode) {
                exitSearchMode();
                renderTimeline();
            }
            return;
        }

        debounceTimer = setTimeout(function () {
            performSearch(query);
        }, 300);
    }

    async function performSearch(query) {
        searchMode = true;
        $timelineContainer.classList.add('hidden');
        $searchResults.classList.remove('hidden');
        $emptyState.classList.add('hidden');

        var results = await fetchSearch(query);
        renderSearchResults(query, results);
    }

    function renderSearchResults(query, results) {
        $searchResultsHeader.innerHTML = 'Results for <strong>' + escapeHtml(query) + '</strong> (' + results.length + ' found)';

        $searchResultsList.innerHTML = '';

        if (results.length === 0) {
            $searchResultsList.innerHTML = '<p style="color:var(--text-muted);padding:2rem 0;text-align:center;">No results found.</p>';
            return;
        }

        results.forEach(function (seg) {
            var item = document.createElement('div');
            item.className = 'search-result-item';

            var colorBar = document.createElement('div');
            colorBar.className = 'search-result-color';
            colorBar.style.background = getCategoryColorRaw(seg.category || 'other');
            item.appendChild(colorBar);

            var info = document.createElement('div');
            info.className = 'search-result-info';

            var title = document.createElement('div');
            title.className = 'search-result-title';
            title.textContent = seg.window_title || seg.app_name || 'Unknown';
            info.appendChild(title);

            var sub = document.createElement('div');
            sub.className = 'search-result-sub';
            sub.textContent = seg.app_name || '';
            info.appendChild(sub);

            item.appendChild(info);

            var time = document.createElement('div');
            time.className = 'search-result-time';
            var dateStr = seg.start_time ? seg.start_time.slice(0, 10) : '';
            var timeStr = seg.start_time ? formatTimeFromISO(seg.start_time) : '';
            time.textContent = dateStr + ' ' + timeStr;
            item.appendChild(time);

            item.addEventListener('click', function () {
                // Open segment detail
                fetchSegmentDetail(seg.id).then(function (detail) {
                    if (detail) renderSegmentDetail(detail);
                });
            });

            $searchResultsList.appendChild(item);
        });
    }

    function renderSegmentDetail(seg) {
        // For individual segment detail from search
        var color = getCategoryColorRaw(seg.category || 'other');
        $detailTitle.textContent = seg.window_title || seg.app_name || 'Unknown';
        $detailTitle.style.color = color;

        var html = '<div class="detail-meta">';
        html += detailMetaItem('Time', formatTimeRange(seg.start_time, seg.end_time));
        html += detailMetaItem('Duration', formatDurationFromTimes(seg.start_time, seg.end_time));
        if (seg.app_name) html += detailMetaItem('App', escapeHtml(seg.app_name));
        if (seg.start_time) html += detailMetaItem('Date', seg.start_time.slice(0, 10));
        html += '</div>';

        if (seg.extraction) {
            var ext = seg.extraction;
            html += '<div class="detail-extraction">';
            html += '<div class="detail-extraction-header">';
            html += '<span class="detail-extraction-type">' + escapeHtml(ext.content_type || 'content') + '</span>';
            html += '</div>';
            if (ext.title) {
                html += '<p style="margin-bottom:0.4rem;font-weight:500;font-size:0.85rem;">' + escapeHtml(ext.title) + '</p>';
            }
            if (ext.body) {
                html += '<div class="detail-extraction-body">' + escapeHtml(ext.body.slice(0, 500)) + '</div>';
            }
            html += '</div>';
        }

        $detailContent.innerHTML = html;
        $detailPanel.classList.remove('hidden');
        document.body.classList.add('detail-open');
    }

    function exitSearchMode() {
        searchMode = false;
        $searchResults.classList.add('hidden');
        $timelineContainer.classList.remove('hidden');
    }

    function clearSearch() {
        $searchInput.value = '';
        $searchClear.classList.add('hidden');
        if (searchMode) {
            exitSearchMode();
            renderTimeline();
        }
        $searchInput.focus();
    }

    // =========================================================================
    // Date navigation
    // =========================================================================
    function navigateDate(offset) {
        var d = new Date(currentDate + 'T12:00:00');
        d.setDate(d.getDate() + offset);
        currentDate = d.toISOString().slice(0, 10);
        updateDateDisplay();
        fetchTimeline(currentDate);
        closeDateDropdown();
    }

    function goToDate(dateStr) {
        currentDate = dateStr;
        updateDateDisplay();
        fetchTimeline(currentDate);
        closeDateDropdown();
    }

    function updateDateDisplay() {
        $dateDisplay.textContent = formatDateLabel(currentDate);
    }

    function toggleDateDropdown() {
        if (!$dateDropdown.classList.contains('hidden')) {
            closeDateDropdown();
            return;
        }

        // Position below the date button
        var rect = $dateDisplay.getBoundingClientRect();
        $dateDropdown.style.top = (rect.bottom + 4) + 'px';
        $dateDropdown.style.right = (window.innerWidth - rect.right) + 'px';
        $dateDropdown.style.left = 'auto';

        // Populate
        $dateList.innerHTML = '';
        var dates = availableDates.length > 0 ? availableDates : [currentDate];
        dates.forEach(function (dateStr) {
            var li = document.createElement('li');
            if (dateStr === currentDate) li.className = 'active';
            li.textContent = dateStr + '  ' + formatDateLabel(dateStr);
            li.addEventListener('click', function () { goToDate(dateStr); });
            $dateList.appendChild(li);
        });

        $dateDropdown.classList.remove('hidden');
    }

    function closeDateDropdown() {
        $dateDropdown.classList.add('hidden');
    }

    // =========================================================================
    // UI state helpers
    // =========================================================================
    function showLoading(show) {
        if (show) {
            $loading.classList.remove('hidden');
            $emptyState.classList.add('hidden');
        } else {
            $loading.classList.add('hidden');
        }
    }

    function showEmpty(show) {
        if (show) {
            $emptyState.classList.remove('hidden');
        } else {
            $emptyState.classList.add('hidden');
        }
    }

    function showError(message) {
        $errorMessage.textContent = message;
        $errorBanner.classList.remove('hidden');
    }

    function hideError() {
        $errorBanner.classList.add('hidden');
    }

    // =========================================================================
    // Time helpers
    // =========================================================================

    /** Parse "HH:MM" to minutes from midnight. */
    function parseTimeToMinutes(timeStr) {
        var parts = timeStr.split(':');
        return parseInt(parts[0], 10) * 60 + parseInt(parts[1], 10);
    }

    /** Get minutes from midnight in local timezone from an ISO timestamp. */
    function segmentStartMinutes(segment) {
        var d = new Date(segment.start_time);
        return d.getHours() * 60 + d.getMinutes();
    }

    /** Get segment duration in minutes. */
    function segmentDurationMinutes(segment) {
        if (!segment.end_time) return 1;
        return Math.max(1, (new Date(segment.end_time) - new Date(segment.start_time)) / 60000);
    }

    /** Format total seconds to human-readable duration. */
    function formatDuration(totalSeconds) {
        if (totalSeconds == null || totalSeconds < 60) return '<1m';
        var m = Math.floor(totalSeconds / 60);
        if (m < 60) return m + 'm';
        var h = Math.floor(m / 60);
        var rm = m % 60;
        return rm > 0 ? h + 'h ' + rm + 'm' : h + 'h';
    }

    /** Format duration from two ISO timestamps. */
    function formatDurationFromTimes(startISO, endISO) {
        if (!endISO) return 'ongoing';
        var ms = new Date(endISO) - new Date(startISO);
        return formatDuration(Math.floor(ms / 1000));
    }

    /** Format time range from ISO strings. */
    function formatTimeRange(startISO, endISO) {
        var s = formatTimeFromISO(startISO);
        var e = endISO ? formatTimeFromISO(endISO) : 'ongoing';
        return s + ' \u2013 ' + e;
    }

    /** Format ISO timestamp to local "HH:MM" time string. */
    function formatTimeFromISO(isoStr) {
        if (!isoStr) return '';
        var d = new Date(isoStr);
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }

    /** Format minutes from midnight to "H:MM AM/PM" or "HH:MM". */
    function formatHourMinute(totalMin) {
        var h = Math.floor(totalMin / 60);
        var m = totalMin % 60;
        var d = new Date();
        d.setHours(h, m, 0, 0);
        return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    }

    /** Format ISO date to user-friendly label. */
    function formatDateLabel(dateStr) {
        var d = new Date(dateStr + 'T12:00:00');
        var today = new Date();
        var todayStr = today.toISOString().slice(0, 10);
        var yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);
        var yesterdayStr = yesterday.toISOString().slice(0, 10);

        if (dateStr === todayStr) return 'Today';
        if (dateStr === yesterdayStr) return 'Yesterday';

        return d.toLocaleDateString(undefined, {
            weekday: 'short',
            month: 'short',
            day: 'numeric',
            year: 'numeric',
        });
    }

    /** Check if a date string (YYYY-MM-DD) is today. */
    function isToday(dateStr) {
        return dateStr === new Date().toISOString().slice(0, 10);
    }

    // =========================================================================
    // Color mapping
    // =========================================================================
    function getCategoryColorRaw(category) {
        var map = {
            browser:       '#4ecdc4',
            ide:           '#ff6b6b',
            communication: '#ffd93d',
            idle:          '#6c757d',
            other:         '#a29bfe',
        };
        return map[category] || map.other;
    }

    // =========================================================================
    // Security
    // =========================================================================
    function escapeHtml(str) {
        if (!str) return '';
        var el = document.createElement('span');
        el.textContent = str;
        return el.innerHTML;
    }

})();
