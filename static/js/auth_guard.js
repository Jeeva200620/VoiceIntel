/**
 * VoiceIntel Online — Authentication Guard & Global Fetch Interceptor
 */

(function () {
    const token = localStorage.getItem('access_token');
    const path = window.location.pathname;

    // Route Guard: redirect to login if no token and not on login page
    if (!token && path !== '/login') {
        window.location.href = '/login';
        return;
    }

    // Intercept fetch calls to inject JWT token and auto-route to Render backend when on external frontend (Vercel)
    const originalFetch = window.fetch;
    const RENDER_BACKEND = 'https://voiceintel-n6x6.onrender.com';

    window.fetch = async function (url, options = {}) {
        const host = window.location.hostname;
        if (typeof url === 'string' && url.startsWith('/') && !url.startsWith('//') && host !== 'voiceintel-n6x6.onrender.com' && !host.includes('localhost') && !host.includes('127.0.0.1')) {
            url = RENDER_BACKEND + url;
        }

        const currentToken = localStorage.getItem('access_token');
        if (currentToken) {
            options.headers = options.headers || {};
            if (options.headers instanceof Headers) {
                options.headers.set('Authorization', `Bearer ${currentToken}`);
            } else if (Array.isArray(options.headers)) {
                const hasAuth = options.headers.some(h => h[0].toLowerCase() === 'authorization');
                if (!hasAuth) options.headers.push(['Authorization', `Bearer ${currentToken}`]);
            } else {
                if (!options.headers['Authorization'] && !options.headers['authorization']) {
                    options.headers['Authorization'] = `Bearer ${currentToken}`;
                }
            }
        }

        const showWakeBanner = (show) => {
            let banner = document.getElementById('vi-wakeup-banner');
            if (!show) {
                if (banner) banner.remove();
                return;
            }
            if (!banner && document.body) {
                banner = document.createElement('div');
                banner.id = 'vi-wakeup-banner';
                banner.style.cssText = 'position:fixed;bottom:16px;right:16px;z-index:9999;background:#1e293b;color:#f8fafc;padding:10px 14px;border-radius:8px;font-size:13px;box-shadow:0 4px 12px rgba(0,0,0,0.25);border:1px solid #334155;';
                banner.textContent = 'Waking up server (free-tier cold start, ~20–30s)...';
                document.body.appendChild(banner);
            }
        };

        try {
            let response = await originalFetch(url, options);
            if ([502, 503, 504].includes(response.status) && !options._retriedColdStart) {
                showWakeBanner(true);
                await new Promise(r => setTimeout(r, 4000));
                response = await originalFetch(url, { ...options, _retriedColdStart: true });
                showWakeBanner(false);
            }
            if (response.status === 401) {
                // Clear token and force redirect
                localStorage.removeItem('access_token');
                if (window.location.pathname !== '/login') {
                    window.location.href = '/login';
                }
            }
            return response;
        } catch (error) {
            if (!options._retriedColdStart) {
                try {
                    showWakeBanner(true);
                    await new Promise(r => setTimeout(r, 4000));
                    const retryResp = await originalFetch(url, { ...options, _retriedColdStart: true });
                    showWakeBanner(false);
                    return retryResp;
                } catch (retryErr) {
                    showWakeBanner(false);
                    console.error('Fetch intercept retry error:', retryErr);
                    throw retryErr;
                }
            }
            showWakeBanner(false);
            console.error('Fetch intercept error:', error);
            throw error;
        }
    };
})();

// Helper function to logout
function logoutUser() {
    localStorage.removeItem('access_token');
    window.location.href = '/login';
}

// Fetch current user
async function fetchUserProfile() {
    try {
        const response = await fetch('/auth/me');
        if (!response.ok) return null;
        const result = await response.json();
        if (result.success) {
            return result.data;
        }
    } catch (e) {
        console.error('Error fetching user profile:', e);
    }
    return null;
}

// Upgrade user to Enterprise tier
async function upgradeToEnterprise() {
    try {
        const response = await fetch('/auth/upgrade', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        if (!response.ok) throw new Error('Upgrade request failed');
        const result = await response.json();
        if (result.success) {
            alert('🎉 Congratulations! You have successfully upgraded to the Enterprise Plan.');
            window.location.reload();
        }
    } catch (e) {
        console.error('Error upgrading plan:', e);
        alert('Could not upgrade to Enterprise: ' + e.message);
    }
}

// Update DOM elements across pages dynamically
function updateUIForUser(user) {
    if (!user) return;

    const path = window.location.pathname;
    const dispName = user.display_name || user.username;
    const userEmail = user.email || 'No email registered';

    // --- Global Top Nav & Sidebar Updates (All Pages) ---
    const dropUser = document.getElementById('dropdownUsername');
    const dropEmail = document.getElementById('dropdownEmail');
    if (dropUser) dropUser.textContent = dispName;
    if (dropEmail) dropEmail.textContent = userEmail;

    const sidebarName = document.getElementById('sidebarCuratorName');
    const sidebarTier = document.getElementById('sidebarCuratorTier');
    if (sidebarName) sidebarName.textContent = dispName;
    if (sidebarTier) sidebarTier.textContent = `${user.tier} Tier`;

    // --- Index/Dashboard Page Updates ---
    if (path === '/' || path === '/index.html') {
        const quotaText = document.getElementById('sidebarQuotaText');
        const quotaBar = document.getElementById('sidebarQuotaBar');
        const planTier = document.getElementById('sidebarPlanTier');
        const upgradeBtn = document.getElementById('sidebarUpgradeBtn');

        if (quotaText) {
            if (user.tier === 'Enterprise') {
                quotaText.textContent = `${user.transcriptions_used} / Unlimited`;
            } else {
                quotaText.textContent = `${user.transcriptions_used} / ${user.transcriptions_limit}`;
            }
        }

        if (quotaBar) {
            const limit = user.tier === 'Enterprise' ? 9999 : user.transcriptions_limit;
            const pct = Math.min(100, (user.transcriptions_used / limit) * 100);
            quotaBar.style.width = `${pct}%`;
        }

        if (planTier) planTier.textContent = `${user.tier} Tier`;

        if (upgradeBtn) {
            if (user.tier === 'Free') {
                upgradeBtn.classList.remove('hidden');
            } else {
                upgradeBtn.classList.add('hidden');
            }
        }
    }

    // --- Settings Page Updates ---
    if (path === '/settings' || path === '/settings.html') {
        const setTierTitle = document.getElementById('settingsTierTitle');
        const setQuotaText = document.getElementById('settingsQuotaText');
        const setQuotaBar = document.getElementById('settingsQuotaBar');

        if (setTierTitle) setTierTitle.textContent = `${user.tier} Plan`;
        if (setQuotaText) {
            if (user.tier === 'Enterprise') {
                setQuotaText.textContent = `${user.transcriptions_used} / Unlimited`;
            } else {
                setQuotaText.textContent = `${user.transcriptions_used} / ${user.transcriptions_limit}`;
            }
        }
        if (setQuotaBar) {
            const limit = user.tier === 'Enterprise' ? 9999 : user.transcriptions_limit;
            const pct = Math.min(100, (user.transcriptions_used / limit) * 100);
            setQuotaBar.style.width = `${pct}%`;
        }
    }

    // --- Account Page Updates ---
    if (path === '/account' || path === '/account.html') {
        const profileName = document.getElementById('accountProfileName');
        const profileEmail = document.getElementById('accountProfileEmail');
        const profileTierBadge = document.getElementById('accountProfileTierBadge');
        const profileFullName = document.getElementById('accountProfileFullName');
        const profileProfEmail = document.getElementById('accountProfileProfessionalEmail');
        
        const planTitle = document.getElementById('accountPlanTitle');
        const planBadge = document.getElementById('accountPlanBadge');
        const quotaText = document.getElementById('accountQuotaText');
        const quotaBar = document.getElementById('accountQuotaBar');
        
        const upgradeBtn = document.getElementById('accountUpgradeBtn');
        const priorityTitle = document.getElementById('accountPriorityTitle');
        const prioritySub = document.getElementById('accountPrioritySub');

        if (profileName) profileName.textContent = dispName;
        if (profileEmail) profileEmail.textContent = userEmail;
        if (profileFullName) profileFullName.textContent = dispName;
        if (profileProfEmail) profileProfEmail.textContent = userEmail;
        
        if (profileTierBadge) {
            profileTierBadge.textContent = `${user.tier} Plan`;
            if (user.tier === 'Enterprise') {
                profileTierBadge.className = "px-3 py-1 bg-amber-500 text-white rounded-full text-xs font-bold uppercase tracking-wider";
            }
        }

        if (planTitle) planTitle.textContent = `${user.tier} Plan`;
        if (planBadge) {
            planBadge.textContent = user.tier;
            if (user.tier === 'Enterprise') {
                planBadge.className = "bg-amber-400 text-amber-950 px-3 py-1 rounded-lg text-xs font-bold uppercase";
            }
        }

        if (quotaText) {
            if (user.tier === 'Enterprise') {
                quotaText.textContent = `${user.transcriptions_used} / Unlimited`;
            } else {
                quotaText.textContent = `${user.transcriptions_used} / ${user.transcriptions_limit}`;
            }
        }

        if (quotaBar) {
            const limit = user.tier === 'Enterprise' ? 9999 : user.transcriptions_limit;
            const pct = Math.min(100, (user.transcriptions_used / limit) * 100);
            quotaBar.style.width = `${pct}%`;
        }

        if (priorityTitle && prioritySub) {
            if (user.tier === 'Enterprise') {
                priorityTitle.textContent = 'Priority Processing Active';
                prioritySub.textContent = 'Sub-100ms latency guaranteed.';
            } else {
                priorityTitle.textContent = 'Standard Cloud Queue';
                prioritySub.textContent = 'Powered by Groq Whisper & Llama 3.3 70B.';
            }
        }

        if (upgradeBtn) {
            if (user.tier === 'Enterprise') {
                upgradeBtn.textContent = 'Enterprise Enabled';
                upgradeBtn.disabled = true;
                upgradeBtn.className = "w-full py-3 bg-amber-500/20 text-amber-100 rounded-xl font-bold cursor-not-allowed transition-all text-xs";
            } else {
                upgradeBtn.textContent = 'Upgrade to Enterprise Plan';
                upgradeBtn.disabled = false;
                upgradeBtn.className = "w-full py-3 bg-white text-primary rounded-xl font-bold hover:bg-orange-50 active:scale-95 transition-all text-xs shadow";
            }
        }
    }
}

// Automatically fetch profile and update UI on load
document.addEventListener('DOMContentLoaded', async () => {
    if (localStorage.getItem('access_token')) {
        const user = await fetchUserProfile();
        if (user) {
            updateUIForUser(user);
        }
    }
});

