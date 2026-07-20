/* ═══════════════════════════════════════════════════════════════════════
   LinkedIn Agent Dashboard — JavaScript
   ═══════════════════════════════════════════════════════════════════════ */

const API_BASE = '';
let currentSection = 'dashboard';
let currentSearchTab = 'people';
let ws = null;
let refreshInterval = null;

// ── API Helper ──────────────────────────────────────────────────────

async function api(endpoint, method = 'GET', body = null) {
    const opts = {
        method,
        headers: { 'Content-Type': 'application/json' },
    };
    if (body) opts.body = JSON.stringify(body);
    try {
        const res = await fetch(API_BASE + endpoint, opts);
        const data = await res.json();
        return data;
    } catch (err) {
        console.error('API error:', err);
        showToast('Connection error: ' + err.message, 'error');
        return { success: false, error: err.message };
    }
}

// ── Toast Notifications ─────────────────────────────────────────────

function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.animation = 'slideOut 0.3s ease forwards';
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

// ── Loading ─────────────────────────────────────────────────────────

function showLoading(containerId) {
    const el = document.getElementById(containerId);
    if (el) el.innerHTML = '<div class="loading-overlay"><span class="spinner"></span> Loading...</div>';
}

function hideLoading(containerId) {
    const el = document.getElementById(containerId);
    if (el && el.querySelector('.loading-overlay')) el.innerHTML = '';
}

// ── Time Formatting ─────────────────────────────────────────────────

function formatTime(ts) {
    if (!ts) return '—';
    const d = new Date(ts);
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

// ── Navigation ──────────────────────────────────────────────────────

function initNavigation() {
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const section = item.dataset.section;
            switchSection(section);
        });
    });

    // Mobile menu toggle
    document.getElementById('menuToggle')?.addEventListener('click', () => {
        document.getElementById('sidebar').classList.toggle('open');
    });
}

function switchSection(section) {
    // Update nav
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    document.querySelector(`.nav-item[data-section="${section}"]`)?.classList.add('active');

    // Update sections
    document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
    document.getElementById(`section-${section}`)?.classList.add('active');

    // Update header title
    const titles = {
        dashboard: 'Dashboard', profile: 'Profile', network: 'Network',
        messages: 'Messages', content: 'Content', search: 'Search',
        jobs: 'Jobs', feed: 'Feed', notifications: 'Notifications',
        campaigns: 'Campaigns', settings: 'Settings'
    };
    document.getElementById('pageTitle').textContent = titles[section] || section;

    currentSection = section;

    // Close mobile sidebar
    document.getElementById('sidebar')?.classList.remove('open');

    // Load section data
    loadSectionData(section);
}

function loadSectionData(section) {
    switch (section) {
        case 'dashboard': loadDashboard(); break;
        case 'campaigns': loadCampaignTypes(); loadCampaigns(); break;
        case 'settings': loadSettings(); break;
    }
}

// ── Agent Control ───────────────────────────────────────────────────

async function startAgent() {
    showToast('Starting agent...', 'info');
    const res = await api('/api/start', 'POST');
    if (res.success) {
        showToast('Agent started!', 'success');
        updateAgentStatus(true);
        loadDashboard();
    } else {
        showToast('Failed to start: ' + (res.error || 'Unknown error'), 'error');
    }
}

async function stopAgent() {
    const res = await api('/api/stop', 'POST');
    if (res.success) {
        showToast('Agent stopped', 'info');
        updateAgentStatus(false);
    } else {
        showToast('Failed to stop: ' + (res.error || ''), 'error');
    }
}

function updateAgentStatus(running) {
    const dot = document.querySelector('#agentStatusIndicator .status-dot');
    const text = document.getElementById('agentStatusText');
    const startBtn = document.getElementById('startBtn');
    const stopBtn = document.getElementById('stopBtn');
    const statStatus = document.getElementById('stat-status');

    if (running) {
        dot.className = 'status-dot status-dot--running';
        text.textContent = 'Running';
        startBtn.style.display = 'none';
        stopBtn.style.display = 'inline-flex';
        if (statStatus) statStatus.textContent = 'Running';
    } else {
        dot.className = 'status-dot status-dot--stopped';
        text.textContent = 'Stopped';
        startBtn.style.display = 'inline-flex';
        stopBtn.style.display = 'none';
        if (statStatus) statStatus.textContent = 'Stopped';
    }
}

// ── Dashboard ───────────────────────────────────────────────────────

async function loadDashboard() {
    // Status
    const statusRes = await api('/api/status');
    if (statusRes.success && statusRes.data) {
        const d = statusRes.data;
        updateAgentStatus(d.is_running);

        // Rate limits
        const rlContainer = document.getElementById('rateLimitsContainer');
        if (d.rate_limits && Object.keys(d.rate_limits).length > 0) {
            rlContainer.innerHTML = Object.entries(d.rate_limits).map(([key, val]) => {
                const pct = val.limit > 0 ? (val.used / val.limit) * 100 : 0;
                let fillClass = '';
                if (pct > 80) fillClass = 'rate-limit-item__fill--danger';
                else if (pct > 50) fillClass = 'rate-limit-item__fill--warning';
                return `
                    <div class="rate-limit-item">
                        <span class="rate-limit-item__label">${key.replace(/_/g, ' ')}</span>
                        <div class="rate-limit-item__bar">
                            <div class="rate-limit-item__fill ${fillClass}" style="width:${Math.min(pct, 100)}%"></div>
                        </div>
                        <span class="rate-limit-item__count">${val.used}/${val.limit}</span>
                    </div>
                `;
            }).join('');
        } else {
            rlContainer.innerHTML = '<p class="text-muted">Start the agent to see rate limits</p>';
        }

        // Stats
        if (d.stats) {
            document.getElementById('stat-actions-today').textContent = d.stats.today_actions || 0;
            document.getElementById('stat-connections').textContent = d.stats.total_connections || 0;
            document.getElementById('stat-messages').textContent = d.stats.total_messages || 0;

            // Today's activity
            const actContainer = document.getElementById('todayActivityContainer');
            if (d.stats.today_by_type && Object.keys(d.stats.today_by_type).length > 0) {
                actContainer.innerHTML = Object.entries(d.stats.today_by_type).map(([type, count]) => `
                    <div class="activity-item">
                        <span class="activity-item__type">${type.replace(/_/g, ' ')}</span>
                        <span class="activity-item__count">${count}</span>
                    </div>
                `).join('');
            } else {
                actContainer.innerHTML = '<p class="text-muted">No activity today</p>';
            }
        }
    }

    // Recent actions
    const actionsRes = await api('/api/actions');
    if (actionsRes.success && actionsRes.data) {
        const tbody = document.querySelector('#recentActionsTable tbody');
        tbody.innerHTML = actionsRes.data.slice(0, 15).map(a => `
            <tr>
                <td>${formatTime(a.timestamp)}</td>
                <td>${a.action_type.replace(/_/g, ' ')}</td>
                <td class="text-muted">${(a.target || '').substring(0, 50)}</td>
                <td><span class="badge badge--${a.status === 'success' ? 'success' : 'error'}">${a.status}</span></td>
            </tr>
        `).join('');
    }
}

// ── Profile ─────────────────────────────────────────────────────────

async function viewProfile() {
    const url = document.getElementById('profileUrl').value;
    if (!url) { showToast('Enter a profile URL', 'warning'); return; }
    showToast('Viewing profile...', 'info');
    const res = await api('/api/profile/view', 'POST', { url });
    if (res.success && res.data) {
        showProfileResult(res.data);
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function viewMyProfile() {
    showToast('Loading your profile...', 'info');
    const res = await api('/api/profile/me', 'POST');
    if (res.success && res.data) {
        showProfileResult(res.data);
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

function showProfileResult(data) {
    const card = document.getElementById('profileResultCard');
    card.style.display = 'block';
    document.getElementById('profileName').textContent = data.name || '—';
    document.getElementById('profileHeadline').textContent = data.headline || '—';
    document.getElementById('profileLocation').textContent = '📍 ' + (data.location || '—');
    document.getElementById('profileAbout').textContent = data.about || 'No about section';
    showToast('Profile loaded!', 'success');
}

// ── Network ─────────────────────────────────────────────────────────

async function sendConnection() {
    const url = document.getElementById('connectUrl').value;
    const note = document.getElementById('connectNote').value;
    if (!url) { showToast('Enter a profile URL', 'warning'); return; }
    showToast('Sending connection...', 'info');
    const res = await api('/api/network/connect', 'POST', { url, note });
    if (res.success) {
        showToast('Connection request sent!', 'success');
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function acceptConnections() {
    const limit = parseInt(document.getElementById('acceptLimit').value) || 0;
    showToast('Accepting connections...', 'info');
    const res = await api('/api/network/accept', 'POST', { limit });
    if (res.success && res.data) {
        showToast(`Accepted ${res.data.length} connections!`, 'success');
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function loadPending() {
    showLoading('pendingList');
    const res = await api('/api/network/pending');
    const container = document.getElementById('pendingList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(i => `<div class="result-item"><div class="result-item__title">${i.name}</div><div class="result-item__subtitle">${i.headline || ''}</div></div>`).join('')
            : '<p class="text-muted">No pending invitations</p>';
    }
}

async function loadSent() {
    showLoading('sentList');
    const res = await api('/api/network/sent');
    const container = document.getElementById('sentList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(i => `<div class="result-item"><div class="result-item__title">${i.name}</div><div class="result-item__subtitle">${i.headline || ''}</div></div>`).join('')
            : '<p class="text-muted">No sent invitations</p>';
    }
}

// ── Messages ────────────────────────────────────────────────────────

async function sendMessage() {
    const url = document.getElementById('msgProfileUrl').value;
    const text = document.getElementById('msgText').value;
    if (!url || !text) { showToast('Enter URL and message', 'warning'); return; }
    showToast('Sending message...', 'info');
    const res = await api('/api/message/send', 'POST', { profile_url: url, text });
    if (res.success) {
        showToast('Message sent!', 'success');
        document.getElementById('msgText').value = '';
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function readConversation() {
    const contact = document.getElementById('readContact').value;
    if (!contact) { showToast('Enter a contact name', 'warning'); return; }
    showLoading('conversationThread');
    const res = await api('/api/message/read', 'POST', { contact });
    const container = document.getElementById('conversationThread');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(m => `<div class="result-item"><div class="result-item__title">${m.sender || 'Unknown'}</div><div class="result-item__subtitle">${m.text}</div><div class="result-item__meta">${m.timestamp || ''}</div></div>`).join('')
            : '<p class="text-muted">No messages found</p>';
    }
}

async function loadConversations() {
    showLoading('conversationsList');
    const res = await api('/api/messages');
    const container = document.getElementById('conversationsList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(c => `<div class="result-item"><div class="result-item__title">${c.contact_name}${c.unread ? ' 🔴' : ''}</div><div class="result-item__subtitle">${c.last_message_preview || ''}</div><div class="result-item__meta">${c.timestamp || ''}</div></div>`).join('')
            : '<p class="text-muted">No conversations</p>';
    }
}

// ── Content ─────────────────────────────────────────────────────────

async function createPost() {
    const text = document.getElementById('postText').value;
    const image = document.getElementById('postImage').value;
    if (!text) { showToast('Enter post content', 'warning'); return; }
    showToast('Creating post...', 'info');
    const res = await api('/api/content/post', 'POST', { text, image_path: image || null });
    if (res.success) {
        showToast('Post published!', 'success');
        document.getElementById('postText').value = '';
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function likePost() {
    const url = document.getElementById('interactPostUrl').value;
    if (!url) { showToast('Enter a post URL', 'warning'); return; }
    const res = await api('/api/content/like', 'POST', { url });
    if (res.success) showToast('Post liked!', 'success');
    else showToast('Error: ' + (res.error || 'Failed'), 'error');
}

async function commentPost() {
    const url = document.getElementById('interactPostUrl').value;
    const comment = document.getElementById('interactComment').value;
    if (!url || !comment) { showToast('Enter URL and comment', 'warning'); return; }
    const res = await api('/api/content/comment', 'POST', { url, comment });
    if (res.success) showToast('Comment posted!', 'success');
    else showToast('Error: ' + (res.error || 'Failed'), 'error');
}

// ── Search ──────────────────────────────────────────────────────────

function switchSearchTab(tab) {
    currentSearchTab = tab;
    document.querySelectorAll('#searchTabs .tab').forEach(t => t.classList.remove('active'));
    document.querySelector(`#searchTabs .tab[data-tab="${tab}"]`)?.classList.add('active');
}

async function performSearch() {
    const query = document.getElementById('searchQuery').value;
    if (!query) { showToast('Enter a search query', 'warning'); return; }
    showLoading('searchResults');

    let endpoint = '/api/search/people';
    if (currentSearchTab === 'companies') endpoint = '/api/search/companies';
    else if (currentSearchTab === 'jobs') endpoint = '/api/search/jobs';

    const res = await api(endpoint, 'POST', { query });
    const container = document.getElementById('searchResults');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(r => `<div class="result-item"><div class="result-item__title">${r.name || r.title || '—'}</div><div class="result-item__subtitle">${r.headline || r.industry || r.company || ''}</div><div class="result-item__meta">${r.location || r.followers || ''} ${r.connection_degree || ''}</div></div>`).join('')
            : '<p class="text-muted">No results found</p>';
        showToast(`Found ${res.data.length} results`, 'success');
    } else {
        container.innerHTML = '';
        showToast('Search failed: ' + (res.error || ''), 'error');
    }
}

// ── Jobs ────────────────────────────────────────────────────────────

async function searchJobs() {
    const query = document.getElementById('jobQuery').value;
    const location = document.getElementById('jobLocation').value;
    if (!query) { showToast('Enter job keywords', 'warning'); return; }
    showLoading('jobResults');
    const res = await api('/api/jobs/search', 'POST', { query, location });
    const container = document.getElementById('jobResults');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(j => `<div class="result-item"><div class="result-item__title">${j.title}</div><div class="result-item__subtitle">${j.company} · ${j.location || ''}</div><div class="result-item__meta">${j.posted_time || ''} ${j.applicants || ''}</div></div>`).join('')
            : '<p class="text-muted">No jobs found</p>';
        showToast(`Found ${res.data.length} jobs`, 'success');
    }
}

async function viewJobDetails() {
    const url = document.getElementById('jobActionUrl').value;
    if (!url) { showToast('Enter a job URL', 'warning'); return; }
    showLoading('jobResults');
    const res = await api('/api/jobs/details', 'POST', { url });
    const container = document.getElementById('jobResults');
    if (res.success && res.data) {
        const d = res.data;
        container.innerHTML = `
            <div class="result-item">
                <div class="result-item__title">${d.title || '—'}</div>
                <div class="result-item__subtitle">${d.company || ''} · ${d.location || ''}</div>
                <div class="result-item__meta" style="margin-top:8px; white-space:pre-wrap;">${(d.description || '').substring(0, 500)}</div>
                ${d.easy_apply ? '<div style="margin-top:8px;"><span class="badge badge--success">Easy Apply Available</span></div>' : ''}
            </div>
        `;
    }
}

async function saveJob() {
    const url = document.getElementById('jobActionUrl').value;
    if (!url) { showToast('Enter a job URL', 'warning'); return; }
    const res = await api('/api/jobs/save', 'POST', { url });
    if (res.success) showToast('Job saved!', 'success');
    else showToast('Error: ' + (res.error || ''), 'error');
}

async function applyJob() {
    const url = document.getElementById('jobActionUrl').value;
    if (!url) { showToast('Enter a job URL', 'warning'); return; }
    showToast('Applying...', 'info');
    const res = await api('/api/jobs/apply', 'POST', { url });
    if (res.success) showToast('Application submitted!', 'success');
    else showToast('Error: ' + (res.error || ''), 'error');
}

// ── Feed ────────────────────────────────────────────────────────────

async function loadFeed() {
    showLoading('feedPosts');
    const res = await api('/api/feed');
    const container = document.getElementById('feedPosts');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(p => `<div class="result-item"><div class="result-item__title">${p.author || 'Unknown'}</div><div class="result-item__subtitle">${p.text || ''}</div><div class="result-item__meta">👍 ${p.likes_count || 0} · 💬 ${p.comments_count || 0} · ${p.timestamp || ''}</div></div>`).join('')
            : '<p class="text-muted">No posts loaded</p>';
    }
}

async function getFeed() {
    showLoading('feedList');
    const res = await api('/api/feed');
    const container = document.getElementById('feedList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(p => `<div class="result-item"><div class="result-item__title">${p.author || 'Unknown'}</div><div class="result-item__subtitle">${p.text || ''}</div><div class="result-item__meta">👍 ${p.likes_count || 0} · 💬 ${p.comments_count || 0} · ${p.timestamp || ''}</div></div>`).join('')
            : '<p class="text-muted">No posts loaded</p>';
    }
}

async function scrollFeed() {
    showToast('Scrolling feed...', 'info');
    const res = await api('/api/feed/scroll', 'POST');
    if (res.success) showToast('Feed scrolled!', 'success');
}

// ── Notifications ───────────────────────────────────────────────────

async function loadNotifications() {
    showLoading('notificationsList');
    const res = await api('/api/notifications');
    const container = document.getElementById('notificationsList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(n => `<div class="result-item"><div class="result-item__title">${n.is_read ? '' : '🔵 '}${n.text}</div><div class="result-item__meta">${n.type} · ${n.timestamp || ''}</div></div>`).join('')
            : '<p class="text-muted">No notifications</p>';
    }
}

// ── Settings ────────────────────────────────────────────────────────

async function loadSettings() {
    const res = await api('/api/config');
    const container = document.getElementById('settingsForm');
    if (res.success && res.data) {
        const cfg = res.data;
        let html = '';

        // Rate limits
        html += '<h4 style="margin-bottom:12px; color: var(--text-secondary);">Rate Limits (per day)</h4>';
        html += '<div class="grid grid--3">';
        if (cfg.rate_limits) {
            for (const [key, val] of Object.entries(cfg.rate_limits)) {
                html += `
                    <div class="form-group">
                        <label class="form-label">${key.replace(/_/g, ' ')}</label>
                        <input type="number" class="form-input setting-rate-limit" data-key="${key}" value="${val}" min="0">
                    </div>
                `;
            }
        }
        html += '</div>';

        // Delay range
        html += '<h4 style="margin: 20px 0 12px; color: var(--text-secondary);">Delay Range (seconds)</h4>';
        html += '<div class="grid grid--2">';
        const dr = cfg.delay_range || [3, 8];
        html += `
            <div class="form-group">
                <label class="form-label">Min Delay</label>
                <input type="number" class="form-input" id="settingDelayMin" value="${dr[0]}" step="0.5" min="0.5">
            </div>
            <div class="form-group">
                <label class="form-label">Max Delay</label>
                <input type="number" class="form-input" id="settingDelayMax" value="${dr[1]}" step="0.5" min="1">
            </div>
        `;
        html += '</div>';

        container.innerHTML = html;
    } else {
        container.innerHTML = '<p class="text-muted">Start the agent to view settings</p>';
    }
}

async function saveSettings() {
    const updates = { rate_limits: {} };

    document.querySelectorAll('.setting-rate-limit').forEach(input => {
        updates.rate_limits[input.dataset.key] = parseInt(input.value) || 0;
    });

    const minDelay = parseFloat(document.getElementById('settingDelayMin')?.value) || 3;
    const maxDelay = parseFloat(document.getElementById('settingDelayMax')?.value) || 8;
    updates.delay_range = [minDelay, maxDelay];

    const res = await api('/api/config', 'POST', { updates });
    if (res.success) {
        showToast('Settings saved!', 'success');
    } else {
        showToast('Error saving: ' + (res.error || ''), 'error');
    }
}

// ── Profile Editing ────────────────────────────────────────────────

async function editHeadline() {
    const headline = document.getElementById('editHeadline').value;
    if (!headline) { showToast('Enter a headline', 'warning'); return; }
    showToast('Updating headline...', 'info');
    const res = await api('/api/profile/edit-headline', 'POST', { headline });
    if (res.success) {
        showToast('Headline updated!', 'success');
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function editAbout() {
    const about = document.getElementById('editAbout').value;
    if (!about) { showToast('Enter about text', 'warning'); return; }
    showToast('Updating about...', 'info');
    const res = await api('/api/profile/edit-about', 'POST', { about });
    if (res.success) {
        showToast('About section updated!', 'success');
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

// ── Message Reply ──────────────────────────────────────────────────

async function replyConversation() {
    const contact = document.getElementById('readContact').value;
    const text = document.getElementById('replyText').value;
    if (!contact || !text) { showToast('Enter contact name and reply text', 'warning'); return; }
    showToast('Sending reply...', 'info');
    const res = await api('/api/message/reply', 'POST', { contact, text });
    if (res.success) {
        showToast('Reply sent!', 'success');
        document.getElementById('replyText').value = '';
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

// ── Content: Share, Delete, My Posts ───────────────────────────────

async function sharePost() {
    const url = document.getElementById('interactPostUrl').value;
    if (!url) { showToast('Enter a post URL', 'warning'); return; }
    const comment = document.getElementById('interactComment').value;
    showToast('Sharing post...', 'info');
    const res = await api('/api/content/share', 'POST', { url, comment });
    if (res.success) showToast('Post shared!', 'success');
    else showToast('Error: ' + (res.error || 'Failed'), 'error');
}

async function deletePost() {
    const url = document.getElementById('interactPostUrl').value;
    if (!url) { showToast('Enter a post URL', 'warning'); return; }
    if (!confirm('Are you sure you want to delete this post?')) return;
    showToast('Deleting post...', 'info');
    const res = await api('/api/content/delete', 'POST', { url });
    if (res.success) showToast('Post deleted!', 'success');
    else showToast('Error: ' + (res.error || 'Failed'), 'error');
}

async function loadMyPosts() {
    showLoading('myPostsList');
    const res = await api('/api/content/posts');
    const container = document.getElementById('myPostsList');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(p => `
                <div class="result-item">
                    <div class="result-item__subtitle">${p.text || 'No text'}</div>
                    <div class="result-item__meta">👍 ${p.likes || 0} · 💬 ${p.comments || 0}</div>
                    ${p.post_url ? `<a href="${p.post_url}" target="_blank" style="font-size:11px;color:var(--accent);">View on LinkedIn</a>` : ''}
                </div>`).join('')
            : '<p class="text-muted">No posts found</p>';
    }
}

// ── Feed: Auto Interact ────────────────────────────────────────────

async function autoInteractFeed() {
    showToast('Auto-engaging with feed...', 'info');
    const res = await api('/api/feed/interact', 'POST', { max_likes: 5, max_comments: 2 });
    if (res.success && res.data) {
        showToast(`Liked: ${res.data.likes || 0}, Commented: ${res.data.comments || 0}`, 'success');
    }
}

// ── Campaigns ──────────────────────────────────────────────────────

let campaignTypesData = [];

async function loadCampaignTypes() {
    const res = await api('/api/campaigns/types');
    if (res.success && res.data) {
        campaignTypesData = res.data;
        const select = document.getElementById('campaignType');
        select.innerHTML = '<option value="">Select type...</option>';
        res.data.forEach(t => {
            select.innerHTML += `<option value="${t.id}">${t.name}</option>`;
        });
    }
}

function loadCampaignConfigFields() {
    const typeId = document.getElementById('campaignType').value;
    const container = document.getElementById('campaignConfigFields');
    if (!typeId) { container.innerHTML = ''; return; }

    const typeInfo = campaignTypesData.find(t => t.id === typeId);
    if (!typeInfo || !typeInfo.config_fields) { container.innerHTML = ''; return; }

    let html = '';
    typeInfo.config_fields.forEach(f => {
        if (f.type === 'textarea') {
            html += `<div class="form-group"><label class="form-label">${f.label}</label><textarea class="form-input campaign-config-field" data-key="${f.key}" rows="2" placeholder="${f.label}">${f.default || ''}</textarea></div>`;
        } else if (f.type === 'number') {
            html += `<div class="form-group"><label class="form-label">${f.label}</label><input type="number" class="form-input campaign-config-field" data-key="${f.key}" value="${f.default || 0}" min="0"></div>`;
        } else {
            html += `<div class="form-group"><label class="form-label">${f.label}${f.required ? ' *' : ''}</label><input type="text" class="form-input campaign-config-field" data-key="${f.key}" placeholder="${f.label}"></div>`;
        }
    });
    container.innerHTML = html;
}

async function createCampaign() {
    const name = document.getElementById('campaignName').value;
    const typeId = document.getElementById('campaignType').value;
    if (!name || !typeId) { showToast('Enter a name and select a type', 'warning'); return; }

    const config = {};
    document.querySelectorAll('.campaign-config-field').forEach(el => {
        let val = el.value;
        if (el.type === 'number') val = parseFloat(val) || 0;
        config[el.dataset.key] = val;
    });

    showToast('Creating campaign...', 'info');
    const res = await api('/api/campaigns/create', 'POST', { name, campaign_type: typeId, config });
    if (res.success) {
        showToast('Campaign created!', 'success');
        document.getElementById('campaignName').value = '';
        loadCampaigns();
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function loadCampaigns() {
    const container = document.getElementById('campaignsList');
    if (!container) return;
    const res = await api('/api/campaigns');
    if (res.success && res.data) {
        container.innerHTML = res.data.length > 0
            ? res.data.map(c => `
                <div class="result-item">
                    <div class="result-item__title">${c.name} <span class="badge badge--${c.status === 'running' ? 'warning' : c.status === 'completed' ? 'success' : 'info'}" style="font-size:10px;">${c.status}</span></div>
                    <div class="result-item__subtitle">${c.type.replace(/_/g, ' ')}</div>
                    <div class="result-item__meta">
                        Steps: ${c.results.steps_completed || 0} | Errors: ${c.results.errors || 0}
                        ${c.started_at ? ' | Started: ' + new Date(c.started_at).toLocaleTimeString() : ''}
                    </div>
                    <div style="margin-top:6px; display:flex; gap:4px; flex-wrap:wrap;">
                        ${c.status !== 'running' ? `<button class="btn btn--primary btn--small" onclick="runCampaign('${c.name}')">▶ Run</button>` : `<button class="btn btn--danger btn--small" onclick="stopCampaign()">⏹ Stop</button>`}
                        <button class="btn btn--danger btn--small" onclick="deleteCampaign('${c.name}')">🗑️</button>
                    </div>
                    ${c.results.details && c.results.details.length > 0 ? `<div style="margin-top:6px;"><details><summary style="cursor:pointer;font-size:11px;color:var(--text-muted);">Show details</summary><div style="font-size:11px;color:var(--text-muted);margin-top:4px;max-height:120px;overflow-y:auto;">${c.results.details.map(d => `<div>${d}</div>`).join('')}</div></details></div>` : ''}
                </div>`).join('')
            : '<p class="text-muted">No campaigns created yet</p>';
    }
}

async function runCampaign(name) {
    showToast(`Running campaign: ${name}...`, 'info');
    const res = await api('/api/campaigns/run', 'POST', { name, async_run: true });
    if (res.success) {
        showToast('Campaign started!', 'success');
        setTimeout(loadCampaigns, 2000);
    } else {
        showToast('Error: ' + (res.error || 'Failed'), 'error');
    }
}

async function stopCampaign() {
    const res = await api('/api/campaigns/stop', 'POST');
    if (res.success) {
        showToast('Campaign stop signal sent', 'info');
        setTimeout(loadCampaigns, 1000);
    }
}

async function deleteCampaign(name) {
    if (!confirm(`Delete campaign "${name}"?`)) return;
    const res = await api('/api/campaigns/delete', 'POST', { name });
    if (res.success) {
        showToast('Campaign deleted', 'success');
        loadCampaigns();
    }
}

// ── Log Panel ───────────────────────────────────────────────────────

function toggleLog() {
    document.getElementById('logBody').classList.toggle('collapsed');
}

// ── WebSocket ───────────────────────────────────────────────────────

function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

    ws.onmessage = (event) => {
        const logContent = document.getElementById('logContent');
        logContent.textContent += event.data + '\n';
        // Auto-scroll
        const logBody = document.getElementById('logBody');
        logBody.scrollTop = logBody.scrollHeight;
    };

    ws.onclose = () => {
        console.log('WebSocket closed, reconnecting in 5s...');
        setTimeout(connectWebSocket, 5000);
    };

    ws.onerror = () => {
        ws.close();
    };
}

// ── Init ────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    loadDashboard();
    connectWebSocket();

    // Auto-refresh dashboard every 30 seconds
    refreshInterval = setInterval(() => {
        if (currentSection === 'dashboard') loadDashboard();
    }, 30000);
});
