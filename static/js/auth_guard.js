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

    // Intercept fetch calls to inject JWT token
    const originalFetch = window.fetch;

    window.fetch = async function (url, options = {}) {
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

        try {
            const response = await originalFetch(url, options);
            if (response.status === 401) {
                // Clear token and force redirect
                localStorage.removeItem('access_token');
                if (window.location.pathname !== '/login') {
                    window.location.href = '/login';
                }
            }
            return response;
        } catch (error) {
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
    if (sidebarTier) sidebarTier.textContent = 'Student Project';

    // --- Settings Page Updates ---
    if (path === '/settings' || path === '/settings.html') {
        const setQuotaText = document.getElementById('settingsQuotaText');
        if (setQuotaText) setQuotaText.textContent = `${user.transcriptions_used ?? 0}`;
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

