const Setu = (() => {
  const TOKEN_KEY = "setu_token";
  const USER_KEY = "setu_user";
  const THEME_KEY = "setu-theme";

  function initThemeToggle() {
    const btn = document.getElementById("theme-toggle-btn");
    if (!btn || btn.dataset.themeBound === "1") return;
    btn.dataset.themeBound = "1";
    btn.addEventListener("click", () => {
      const current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
      const next = current === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (_) {
        // Ignore storage restrictions
      }
    });
  }

  function avatarClassFor(username) {
    const str = String(username || "");
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = (hash * 31 + str.charCodeAt(i)) >>> 0;
    }
    return `avatar-grad-${hash % 6}`;
  }

  function formatRelativeTime(ts) {
    if (!ts) return "";
    const date = new Date(ts * 1000);
    const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
    if (diffSec < 60) return "Just now";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    const diffDays = Math.floor(diffSec / 86400);
    if (diffDays <= 7) return `${diffDays}d ago`;
    return date.toLocaleDateString("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  }

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function getCurrentUser() {
    return localStorage.getItem(USER_KEY) || "";
  }

  function saveSession(token, username) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, username);
  }

  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function initials(nameOrUser) {
    const parts = String(nameOrUser || "?").trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return String(nameOrUser || "?").slice(0, 2).toUpperCase();
  }

  function formatTime(ts) {
    if (!ts) return "";
    return new Date(ts * 1000).toLocaleString();
  }

  function formatDegreeBadge(degree) {
    if (degree === 1) return { label: "1st", cls: "badge-degree-1" };
    if (degree === 2) return { label: "2nd", cls: "badge-degree-2" };
    if (degree === 3) return { label: "3rd", cls: "badge-degree-3" };
    return { label: "3+ / Not connected", cls: "badge-muted" };
  }

  function showGlobalAlert(message, type = "error") {
    const el = document.getElementById("global-alert");
    if (!el) return;
    if (!message) {
      el.className = "alert hidden";
      el.textContent = "";
      return;
    }
    el.className = `alert ${type === "success" ? "alert-success" : "alert-error"}`;
    el.textContent = message;
  }

  async function apiFetch(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    const token = getToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    const res = await fetch(path, { ...options, headers });
    const data = await res.json().catch(() => ({}));

    if (res.status === 401 && !path.endsWith("/login") && !path.endsWith("/signup")) {
      clearSession();
      window.location.href = "/login";
      throw new Error("Session expired. Redirecting to login.");
    }

    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function requireLoginOrRedirect() {
    if (!getToken() || !getCurrentUser()) {
      window.location.href = "/login";
      return false;
    }
    return true;
  }

  async function initNavbar() {
    initThemeToggle();
    const page = document.body.dataset.page;
    if (page === "login") return;
    if (!requireLoginOrRedirect()) return;

    const toggle = document.getElementById("nav-toggle");
    const links = document.getElementById("nav-links");
    if (toggle && links) {
      toggle.addEventListener("click", () => {
        const isOpen = links.classList.toggle("open");
        toggle.setAttribute("aria-expanded", String(isOpen));
      });
    }

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        logoutBtn.disabled = true;
        try {
          await apiFetch("/api/logout", { method: "POST" });
        } catch (_) {
          // Clear client session even if token already expired
        }
        clearSession();
        window.location.href = "/login";
      });
    }

    try {
      const reqs = await apiFetch("/api/requests");
      const badge = document.getElementById("nav-req-badge");
      if (badge && reqs.incoming.length > 0) {
        badge.textContent = String(reqs.incoming.length);
        badge.classList.remove("hidden");
      }
    } catch (_) {
      // Non-blocking badge update
    }

    const input = document.getElementById("nav-search");
    const dropdown = document.getElementById("search-dropdown");
    const wrap = document.getElementById("search-wrap");
    if (!input || !dropdown || !wrap) return;

    let timer = null;
    let latestQuery = "";

    const renderDropdown = (html) => {
      dropdown.innerHTML = html;
      dropdown.classList.remove("hidden");
    };

    input.addEventListener("input", () => {
      const prefix = input.value.trim();
      clearTimeout(timer);
      if (!prefix) {
        dropdown.classList.add("hidden");
        dropdown.innerHTML = "";
        return;
      }

      renderDropdown(`<div class="search-empty"><span class="spinner"></span> Searching...</div>`);
      latestQuery = prefix;

      timer = setTimeout(async () => {
        try {
          const data = await apiFetch(`/api/search?prefix=${encodeURIComponent(prefix)}&limit=8`);
          if (latestQuery !== prefix) return;
          if (!data.results.length) {
            renderDropdown(`<div class="search-empty">No students matching "${escapeHtml(prefix)}"</div>`);
            return;
          }
          const itemsHtml = data.results
            .map(
              (u) => `
              <a class="search-item" href="/profile/${encodeURIComponent(u.username)}">
                <span class="avatar">${escapeHtml(initials(u.name || u.username))}</span>
                <div>
                  <div><strong>${escapeHtml(u.name || u.username)}</strong></div>
                  <div class="muted text-sm">@${escapeHtml(u.username)}${
                    u.programme ? ` · ${escapeHtml(u.programme)}` : ""
                  }</div>
                </div>
              </a>`
            )
            .join("");
          renderDropdown(itemsHtml);
        } catch (err) {
          renderDropdown(`<div class="search-empty">${escapeHtml(err.message)}</div>`);
        }
      }, 180);
    });

    document.addEventListener("click", (e) => {
      if (!wrap.contains(e.target)) {
        dropdown.classList.add("hidden");
      }
    });

    input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        dropdown.classList.add("hidden");
      }
    });
  }

  // ------------------------------------------------------------------
  // Login / Signup Page
  // ------------------------------------------------------------------
  function initAuthPage() {
    if (getToken() && getCurrentUser()) {
      window.location.href = "/feed";
      return;
    }

    const tabLogin = document.getElementById("tab-login");
    const tabSignup = document.getElementById("tab-signup");
    const loginForm = document.getElementById("login-form");
    const signupForm = document.getElementById("signup-form");
    const errBox = document.getElementById("auth-error");

    const setErr = (msg) => {
      if (!msg) {
        errBox.classList.add("hidden");
        errBox.textContent = "";
      } else {
        errBox.classList.remove("hidden");
        errBox.textContent = msg;
      }
    };

    const switchTab = (mode) => {
      setErr("");
      const isLogin = mode === "login";
      tabLogin.classList.toggle("active", isLogin);
      tabSignup.classList.toggle("active", !isLogin);
      loginForm.classList.toggle("hidden", !isLogin);
      signupForm.classList.toggle("hidden", isLogin);
    };

    tabLogin.addEventListener("click", () => switchTab("login"));
    tabSignup.addEventListener("click", () => switchTab("signup"));

    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      setErr("");
      const btn = document.getElementById("login-submit");
      btn.disabled = true;
      btn.textContent = "Logging in...";
      try {
        const fd = new FormData(loginForm);
        const res = await apiFetch("/api/login", {
          method: "POST",
          body: JSON.stringify({
            username: fd.get("username"),
            password: fd.get("password"),
          }),
        });
        saveSession(res.token, res.username);
        window.location.href = "/feed";
      } catch (err) {
        setErr(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Log In";
      }
    });

    signupForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      setErr("");
      const btn = document.getElementById("signup-submit");
      btn.disabled = true;
      btn.textContent = "Creating account...";
      try {
        const fd = new FormData(signupForm);
        const username = String(fd.get("username") || "").trim();
        const password = String(fd.get("password") || "");
        const skills = String(fd.get("skills") || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);

        await apiFetch("/api/signup", {
          method: "POST",
          body: JSON.stringify({
            username,
            password,
            name: fd.get("name"),
            programme: fd.get("programme"),
            year: Number(fd.get("year") || 1),
            bio: fd.get("bio"),
            skills,
          }),
        });

        const loginRes = await apiFetch("/api/login", {
          method: "POST",
          body: JSON.stringify({ username, password }),
        });
        saveSession(loginRes.token, loginRes.username);
        window.location.href = "/feed";
      } catch (err) {
        setErr(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Create Account";
      }
    });
  }

  // ------------------------------------------------------------------
  // Landing Page Interactions (Sticky Navbar, Reveals, FAQ, CTAs)
  // ------------------------------------------------------------------
  function initLandingPage() {
    const navbar = document.getElementById("landing-navbar");
    const navToggle = document.getElementById("landing-nav-toggle");
    const navLinks = document.getElementById("landing-nav-links");
    const navSignupBtn = document.getElementById("nav-signup-cta");
    const finalSignupBtn = document.getElementById("final-signup-cta");
    const authCard = document.getElementById("auth-card");
    const tabSignup = document.getElementById("tab-signup");
    const signupUsername = document.getElementById("signup-username");

    const closeMobileMenu = () => {
      if (navLinks && navLinks.classList.contains("open")) {
        navLinks.classList.remove("open");
        if (navToggle) navToggle.setAttribute("aria-expanded", "false");
      }
    };

    if (navToggle && navLinks) {
      navToggle.addEventListener("click", () => {
        const isOpen = navLinks.classList.toggle("open");
        navToggle.setAttribute("aria-expanded", String(isOpen));
      });
      navLinks.querySelectorAll("a").forEach((link) => {
        link.addEventListener("click", closeMobileMenu);
      });
    }

    const scrollToSignup = (focusUsername = false) => {
      closeMobileMenu();
      if (tabSignup) tabSignup.click();
      if (authCard) {
        authCard.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      if (focusUsername && signupUsername) {
        setTimeout(() => signupUsername.focus(), 420);
      }
    };

    if (navSignupBtn) {
      navSignupBtn.addEventListener("click", () => scrollToSignup(true));
    }
    if (finalSignupBtn) {
      finalSignupBtn.addEventListener("click", () => scrollToSignup(true));
    }

    // Sticky glass navbar + subtle background blob parallax
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const parallaxBlobs = Array.from(document.querySelectorAll("[data-parallax]"));
    let ticking = false;

    const onScroll = () => {
      if (navbar) {
        navbar.classList.toggle("navbar-scrolled", window.scrollY > 24);
      }
      if (!reducedMotion && parallaxBlobs.length && !ticking) {
        ticking = true;
        window.requestAnimationFrame(() => {
          const y = window.scrollY;
          parallaxBlobs.forEach((blob) => {
            const speed = parseFloat(blob.dataset.parallax || "0");
            blob.style.transform = `translate3d(0, ${y * speed}px, 0)`;
          });
          ticking = false;
        });
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    // IntersectionObserver scroll-reveal animations
    const reveals = document.querySelectorAll(".reveal");
    if (reducedMotion || !("IntersectionObserver" in window)) {
      reveals.forEach((el) => el.classList.add("is-visible"));
    } else {
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.12, rootMargin: "0px 0px -30px 0px" }
      );
      reveals.forEach((el) => observer.observe(el));
    }

    // FAQ accordion
    document.querySelectorAll(".faq-item").forEach((item) => {
      const trigger = item.querySelector(".faq-trigger");
      if (!trigger) return;
      trigger.addEventListener("click", () => {
        const isOpen = item.classList.toggle("open");
        trigger.setAttribute("aria-expanded", String(isOpen));
      });
    });
  }

  // ------------------------------------------------------------------
  // Home Feed Page (3-column layout)
  // ------------------------------------------------------------------
  async function initFeedPage() {
    if (!requireLoginOrRedirect()) return;

    const currentUser = getCurrentUser();
    const miniProfile = document.getElementById("mini-profile-card");
    const sidebarEvents = document.getElementById("sidebar-events");
    const feedContainer = document.getElementById("feed-container");
    const composerAvatar = document.getElementById("composer-avatar");
    const postForm = document.getElementById("post-form");
    const postText = document.getElementById("post-text");
    const postCharCount = document.getElementById("post-char-count");
    const postStatus = document.getElementById("post-status");
    const postSubmit = document.getElementById("post-submit");
    const pathForm = document.getElementById("find-path-form");
    const pathInput = document.getElementById("find-path-input");
    const pathBtn = document.getElementById("find-path-btn");
    const pathResult = document.getElementById("find-path-result");

    const MAX_POST_CHARS = 500;
    let activeFeedTab = "connections";
    let connectionNameMap = {};
    let currentUserName = currentUser;

    function updateComposerState() {
      const raw = postText.value;
      const len = raw.length;
      postCharCount.textContent = `${len} / ${MAX_POST_CHARS}`;
      postSubmit.disabled = !raw.trim() || len > MAX_POST_CHARS;
    }

    postText.addEventListener("focus", () => {
      postText.rows = 4;
    });
    postText.addEventListener("blur", () => {
      if (!postText.value.trim()) {
        postText.rows = 2;
      }
    });
    postText.addEventListener("input", updateComposerState);
    updateComposerState();

    async function loadLeftAndRight() {
      try {
        const [profileRes, connsRes, myPostsRes, reqsRes, eventsRes] = await Promise.all([
          apiFetch("/api/profile"),
          apiFetch("/api/connections"),
          apiFetch("/api/posts/me"),
          apiFetch("/api/requests"),
          apiFetch("/api/events/upcoming?limit=3"),
        ]);

        const user = profileRes.user;
        currentUserName = user.name || user.username;
        connectionNameMap = {};
        (connsRes.profiles || []).forEach((p) => {
          connectionNameMap[p.username] = p.name || p.username;
        });

        if (composerAvatar) {
          composerAvatar.textContent = initials(currentUserName);
          composerAvatar.className = `avatar ${avatarClassFor(user.username)}`;
        }

        const pendingTotal = reqsRes.incoming.length + reqsRes.outgoing.length;
        const shortcutBadge = document.getElementById("shortcut-req-badge");
        if (shortcutBadge && reqsRes.incoming.length > 0) {
          shortcutBadge.textContent = String(reqsRes.incoming.length);
          shortcutBadge.classList.remove("hidden");
        }

        miniProfile.innerHTML = `
          <div class="row-gap">
            <span class="avatar ${avatarClassFor(user.username)}">${escapeHtml(initials(currentUserName))}</span>
            <div style="min-width: 0;">
              <a href="/profile"><strong>${escapeHtml(currentUserName)}</strong></a>
              <div class="muted text-sm">@${escapeHtml(user.username)}</div>
            </div>
          </div>
          <p class="muted profile-bio-text">
            ${escapeHtml(user.programme || "University Student")} · Year ${escapeHtml(user.year)}
          </p>
          <div class="skills-row">
            ${(user.skills || []).map((s) => `<span class="skill-pill">${escapeHtml(s)}</span>`).join("")}
          </div>
          <div class="stats-row">
            <a href="/network" class="stat-link">
              <strong>${connsRes.connections.length}</strong>
              <span>Connections</span>
            </a>
            <a href="/profile" class="stat-link">
              <strong>${myPostsRes.posts.length}</strong>
              <span>Posts</span>
            </a>
            <a href="/requests" class="stat-link" title="${reqsRes.incoming.length} incoming, ${reqsRes.outgoing.length} outgoing">
              <strong>${pendingTotal}</strong>
              <span>Pending</span>
            </a>
          </div>
          <a href="/profile" class="btn btn-outline btn-sm btn-block">Edit profile</a>
        `;

        const upEvents = eventsRes.events || [];
        if (!upEvents.length) {
          sidebarEvents.innerHTML = `<p class="muted text-sm" style="margin: 0;">No upcoming events yet. <a href="/events">Create one</a></p>`;
        } else {
          sidebarEvents.innerHTML = upEvents
            .map((ev) => {
              const fc = (ev.friends_going || []).length;
              const friendsLabel = fc === 1 ? "1 friend going" : `${fc} friends going`;
              return `
                <a href="/events" class="mini-event-item">
                  <div class="row-between" style="margin-bottom: 0.25rem;">
                    <span class="badge">${escapeHtml(ev.type)}</span>
                    <span class="muted text-xs">${escapeHtml(ev.date)}</span>
                  </div>
                  <div style="font-weight: 600; font-size: 0.9rem;">${escapeHtml(ev.title)}</div>
                  <div class="muted text-xs" style="margin-top: 0.2rem;">${friendsLabel}</div>
                </a>`;
            })
            .join("");
        }
      } catch (err) {
        miniProfile.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
        sidebarEvents.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      }
    }

    function emptyFeedMarkup(isConnections) {
      if (isConnections) {
        return `
          <div class="card empty-state">
            <svg class="empty-illustration" viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <circle cx="22" cy="24" r="8" />
              <circle cx="44" cy="26" r="6" />
              <path d="M10 48c2-8 7-12 12-12s10 4 12 12" stroke-linecap="round" />
              <path d="M38 38c5 1 10 4 12 10" stroke-linecap="round" />
            </svg>
            <p style="margin: 0 0 0.9rem; font-weight: 600; color: var(--text);">Connect with people to see their posts</p>
            <a href="/suggestions" class="btn btn-primary btn-sm">People You May Know</a>
          </div>`;
      }
      return `
        <div class="card empty-state">
          <svg class="empty-illustration" viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <rect x="14" y="10" width="36" height="44" rx="6" />
            <path d="M22 24h20M22 32h20M22 40h12" stroke-linecap="round" />
          </svg>
          <p style="margin: 0; font-weight: 600; color: var(--text);">You haven't shared any posts yet</p>
          <p class="muted text-sm" style="margin: 0.35rem 0 0;">Use the box above to share a project, idea, or question.</p>
        </div>`;
    }

    async function loadPosts() {
      feedContainer.innerHTML = `
        <div class="card post-card skeleton-stack">
          <div class="row-gap">
            <span class="skeleton skeleton-avatar"></span>
            <div class="skeleton-lines">
              <span class="skeleton skeleton-line w-40"></span>
              <span class="skeleton skeleton-line w-25"></span>
            </div>
          </div>
          <span class="skeleton skeleton-line w-100"></span>
          <span class="skeleton skeleton-line w-75"></span>
        </div>`;
      try {
        const data =
          activeFeedTab === "connections"
            ? await apiFetch("/api/feed?limit=20")
            : await apiFetch("/api/posts/me");
        const posts = activeFeedTab === "connections" ? data.feed : data.posts;

        if (!posts.length) {
          feedContainer.innerHTML = emptyFeedMarkup(activeFeedTab === "connections");
          return;
        }

        feedContainer.innerHTML = posts
          .map((p) => {
            const isConn = p.author !== currentUser && Object.prototype.hasOwnProperty.call(connectionNameMap, p.author);
            const authorName =
              p.author === currentUser
                ? currentUserName
                : connectionNameMap[p.author] || p.author;
            const degreePill = isConn ? `<span class="badge badge-degree-1">1st</span>` : "";
            const fullDate = formatTime(p.timestamp);
            const relDate = formatRelativeTime(p.timestamp);

            return `
              <article class="card post-card" data-post-id="${p.id}">
                <div class="row-between" style="align-items: flex-start;">
                  <div class="row-gap">
                    <span class="avatar ${avatarClassFor(p.author)}">${escapeHtml(initials(authorName))}</span>
                    <div>
                      <div class="post-author-row">
                        <a href="/profile/${encodeURIComponent(p.author)}" class="post-author-name">${escapeHtml(authorName)}</a>
                        <span class="post-handle">@${escapeHtml(p.author)}</span>
                        ${degreePill}
                      </div>
                      <div class="muted text-xs" title="${escapeHtml(fullDate)}">${escapeHtml(relDate)}</div>
                    </div>
                  </div>
                  ${
                    p.author === currentUser
                      ? `<button type="button" class="btn btn-danger btn-sm delete-post-btn" data-id="${p.id}" title="Delete post">Delete</button>`
                      : ""
                  }
                </div>
                <p class="post-text">${escapeHtml(p.text)}</p>
              </article>`;
          })
          .join("");

        feedContainer.querySelectorAll(".delete-post-btn").forEach((btn) => {
          btn.addEventListener("click", async () => {
            if (!window.confirm("Delete this post?")) return;
            btn.disabled = true;
            btn.textContent = "Deleting...";
            try {
              await apiFetch(`/api/posts/${btn.dataset.id}`, { method: "DELETE" });
              await Promise.all([loadPosts(), loadLeftAndRight()]);
            } catch (err) {
              showGlobalAlert(err.message);
              btn.disabled = false;
              btn.textContent = "Delete";
            }
          });
        });
      } catch (err) {
        feedContainer.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      }
    }

    pathForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const target = pathInput.value.trim();
      if (!target) return;
      pathBtn.disabled = true;
      pathBtn.textContent = "...";
      pathResult.innerHTML = `<div class="loading-box"><span class="spinner"></span> Searching...</div>`;
      try {
        const [degRes, pRes] = await Promise.all([
          apiFetch(`/api/degree/${encodeURIComponent(target)}`),
          apiFetch(`/api/path/${encodeURIComponent(target)}`),
        ]);
        const deg = formatDegreeBadge(degRes.degree);
        const chain = pRes.path || [];
        if (!chain.length) {
          pathResult.innerHTML = `
            <div class="stack-form" style="gap: 0.45rem;">
              <span class="badge ${deg.cls}" style="width: fit-content;">${escapeHtml(deg.label)}</span>
              <p class="muted text-sm" style="margin: 0;">No connection path found between you and @${escapeHtml(target)}.</p>
            </div>`;
        } else {
          const chips = chain
            .map((node, idx) => {
              const label = node === currentUser ? "You" : node;
              return `${idx > 0 ? '<span class="chain-arrow">→</span>' : ""}<a class="chain-node" href="/profile/${encodeURIComponent(node)}">${escapeHtml(label)}</a>`;
            })
            .join("");
          pathResult.innerHTML = `
            <div class="stack-form" style="gap: 0.45rem;">
              <span class="badge ${deg.cls}" style="width: fit-content;">${escapeHtml(deg.label)}</span>
              <div class="chain-box">${chips}</div>
            </div>`;
        }
      } catch (err) {
        pathResult.innerHTML = `<div class="alert alert-error" style="margin: 0;">${escapeHtml(err.message)}</div>`;
      } finally {
        pathBtn.disabled = false;
        pathBtn.textContent = "Find path";
      }
    });

    document.querySelectorAll("[data-feed-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeFeedTab = btn.dataset.feedTab;
        document
          .querySelectorAll("[data-feed-tab]")
          .forEach((b) => b.classList.toggle("active", b === btn));
        loadPosts();
      });
    });

    postForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = postText.value.trim();
      if (!text || postText.value.length > MAX_POST_CHARS) return;
      showGlobalAlert("");
      postSubmit.disabled = true;
      postSubmit.textContent = "Posting...";
      postStatus.textContent = "";
      try {
        await apiFetch("/api/posts", {
          method: "POST",
          body: JSON.stringify({ text }),
        });
        postText.value = "";
        postText.rows = 2;
        updateComposerState();
        postStatus.textContent = "Published!";
        activeFeedTab = "mine";
        document
          .querySelectorAll("[data-feed-tab]")
          .forEach((b) => b.classList.toggle("active", b.dataset.feedTab === "mine"));
        await Promise.all([loadPosts(), loadLeftAndRight()]);
      } catch (err) {
        showGlobalAlert(err.message);
        updateComposerState();
      } finally {
        postSubmit.textContent = "Post";
      }
    });

    await loadLeftAndRight();
    await loadPosts();
  }

  // ------------------------------------------------------------------
  // Profile Page (Own & Other Users)
  // ------------------------------------------------------------------
  async function initProfilePage() {
    if (!requireLoginOrRedirect()) return;
    const root = document.getElementById("profile-root");
    const currentUser = getCurrentUser();
    const rawTarget = (root.dataset.targetUsername || "").trim();
    const targetUser = rawTarget || currentUser;
    const isSelf = targetUser === currentUser;

    async function render() {
      root.innerHTML = `<div class="card loading-box"><span class="spinner"></span> Loading profile...</div>`;
      try {
        const profileRes = await apiFetch(`/api/profile/${encodeURIComponent(targetUser)}`);
        const u = profileRes.user;

        if (isSelf) {
          const { posts } = await apiFetch("/api/posts/me");
          root.innerHTML = `
            <div class="stack-list">
              <div class="card">
                <div class="profile-banner">
                  <div class="profile-identity">
                    <span class="avatar avatar-lg">${escapeHtml(initials(u.name || u.username))}</span>
                    <div>
                      <div class="profile-name-row">
                        <h1>${escapeHtml(u.name)}</h1>
                        <span class="badge">You</span>
                      </div>
                      <div class="muted">@${escapeHtml(u.username)} · ${escapeHtml(u.programme || "Student")} · Year ${escapeHtml(u.year)}</div>
                      <p style="margin:0.65rem 0;">${escapeHtml(u.bio || "No bio added yet.")}</p>
                      <div class="skills-row">
                        ${(u.skills || []).map((s) => `<span class="skill-pill">${escapeHtml(s)}</span>`).join("")}
                      </div>
                    </div>
                  </div>
                  <button type="button" id="toggle-edit-btn" class="btn btn-outline">Edit Profile</button>
                </div>

                <form id="edit-profile-form" class="stack-form hidden" style="margin-top:1.15rem; padding-top:1rem; border-top:1px solid var(--border);">
                  <div class="grid-2">
                    <label class="field">
                      <span>Full Name</span>
                      <input type="text" name="name" value="${escapeHtml(u.name)}" required />
                    </label>
                    <label class="field">
                      <span>Programme</span>
                      <input type="text" name="programme" value="${escapeHtml(u.programme)}" />
                    </label>
                  </div>
                  <div class="grid-2">
                    <label class="field">
                      <span>Year</span>
                      <input type="number" name="year" min="1" max="6" value="${escapeHtml(u.year)}" />
                    </label>
                    <label class="field">
                      <span>Skills (comma-separated)</span>
                      <input type="text" name="skills" value="${escapeHtml((u.skills || []).join(", "))}" />
                    </label>
                  </div>
                  <label class="field">
                    <span>Bio</span>
                    <textarea name="bio" rows="2">${escapeHtml(u.bio)}</textarea>
                  </label>
                  <div class="btn-group">
                    <button type="submit" class="btn btn-primary" id="save-profile-btn">Save Changes</button>
                    <button type="button" class="btn btn-ghost" id="cancel-edit-btn">Cancel</button>
                  </div>
                </form>
              </div>

              <div class="card">
                <h2>My Posts (${posts.length})</h2>
                ${
                  posts.length
                    ? `<div class="stack-list">${posts
                        .map(
                          (p) => `
                        <div class="card card-nested">
                          <div class="row-between">
                            <span class="muted text-sm">${escapeHtml(formatTime(p.timestamp))}</span>
                            <button type="button" class="btn btn-danger btn-sm del-own-post" data-id="${p.id}">Delete</button>
                          </div>
                          <p class="post-text">${escapeHtml(p.text)}</p>
                        </div>`
                        )
                        .join("")}</div>`
                    : `<p class="muted">You haven't posted anything yet.</p>`
                }
              </div>
            </div>
          `;

          const editForm = document.getElementById("edit-profile-form");
          document.getElementById("toggle-edit-btn").addEventListener("click", () => {
            editForm.classList.toggle("hidden");
          });
          document.getElementById("cancel-edit-btn").addEventListener("click", () => {
            editForm.classList.add("hidden");
          });
          editForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const btn = document.getElementById("save-profile-btn");
            btn.disabled = true;
            btn.textContent = "Saving...";
            try {
              const fd = new FormData(editForm);
              const skills = String(fd.get("skills") || "")
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean);
              await apiFetch("/api/profile", {
                method: "PUT",
                body: JSON.stringify({
                  name: fd.get("name"),
                  programme: fd.get("programme"),
                  year: Number(fd.get("year") || 1),
                  bio: fd.get("bio"),
                  skills,
                }),
              });
              showGlobalAlert("Profile updated.", "success");
              await render();
            } catch (err) {
              showGlobalAlert(err.message);
              btn.disabled = false;
              btn.textContent = "Save Changes";
            }
          });

          root.querySelectorAll(".del-own-post").forEach((btn) => {
            btn.addEventListener("click", async () => {
              btn.disabled = true;
              try {
                await apiFetch(`/api/posts/${btn.dataset.id}`, { method: "DELETE" });
                await render();
              } catch (err) {
                showGlobalAlert(err.message);
                btn.disabled = false;
              }
            });
          });
          return;
        }

        const [degRes, pathRes, mutualRes, connRes, reqRes] = await Promise.all([
          apiFetch(`/api/degree/${encodeURIComponent(targetUser)}`),
          apiFetch(`/api/path/${encodeURIComponent(targetUser)}`),
          apiFetch(`/api/mutuals/${encodeURIComponent(targetUser)}`),
          apiFetch("/api/connections"),
          apiFetch("/api/requests"),
        ]);

        const isConnected = connRes.connections.includes(targetUser);
        const isOutgoing = reqRes.outgoing.includes(targetUser);
        const isIncoming = reqRes.incoming.includes(targetUser);
        const degBadge = formatDegreeBadge(degRes.degree);

        let actionHtml = `<button type="button" class="btn btn-primary" id="btn-connect">Connect</button>`;
        if (isConnected) {
          actionHtml = `
            <span class="badge badge-success">Connected</span>
            <button type="button" class="btn btn-danger btn-sm" id="btn-remove-conn">Remove Connection</button>
          `;
        } else if (isOutgoing) {
          actionHtml = `
            <span class="badge badge-muted">Request Pending</span>
            <button type="button" class="btn btn-outline btn-sm" id="btn-cancel-req">Cancel Request</button>
          `;
        } else if (isIncoming) {
          actionHtml = `
            <button type="button" class="btn btn-primary btn-sm" id="btn-accept-req">Accept Request</button>
            <button type="button" class="btn btn-danger btn-sm" id="btn-reject-req">Reject</button>
          `;
        }

        const chainHtml = pathRes.path.length
          ? pathRes.path
              .map(
                (node, idx) =>
                  `${idx > 0 ? '<span class="chain-arrow">→</span>' : ""}<a class="chain-node" href="/profile/${encodeURIComponent(node)}">${escapeHtml(node)}</a>`
              )
              .join("")
          : `<span class="muted text-sm">No connection path found between you and @${escapeHtml(targetUser)}.</span>`;

        const mutualsHtml = mutualRes.mutuals.length
          ? mutualRes.mutuals
              .map(
                (m) =>
                  `<a class="skill-pill" href="/profile/${encodeURIComponent(m)}">@${escapeHtml(m)}</a>`
              )
              .join("")
          : `<span class="muted text-sm">No mutual connections yet.</span>`;

        root.innerHTML = `
          <div class="stack-list">
            <div class="card">
              <div class="profile-banner">
                <div class="profile-identity">
                  <span class="avatar avatar-lg">${escapeHtml(initials(u.name || u.username))}</span>
                  <div>
                    <div class="profile-name-row">
                      <h1>${escapeHtml(u.name)}</h1>
                      <span class="badge ${degBadge.cls}" title="Degree of connection">${escapeHtml(degBadge.label)}</span>
                    </div>
                    <div class="muted">@${escapeHtml(u.username)} · ${escapeHtml(u.programme || "Student")} · Year ${escapeHtml(u.year)}</div>
                    <p style="margin:0.65rem 0;">${escapeHtml(u.bio || "No bio provided.")}</p>
                    <div class="skills-row">
                      ${(u.skills || []).map((s) => `<span class="skill-pill">${escapeHtml(s)}</span>`).join("")}
                    </div>
                  </div>
                </div>
                <div class="btn-group">${actionHtml}</div>
              </div>
            </div>

            <div class="grid-2-cols">
              <div class="card">
                <h2>Shortest Connection Path</h2>
                <p class="muted text-sm" style="margin-top:0;">Computed in-memory via BFS:</p>
                <div class="chain-box">${chainHtml}</div>
              </div>

              <div class="card">
                <h2>Mutual Connections (${mutualRes.count})</h2>
                <div class="skills-row" style="margin-top:0.5rem;">${mutualsHtml}</div>
              </div>
            </div>
          </div>
        `;

        const bindAction = (id, fn) => {
          const el = document.getElementById(id);
          if (!el) return;
          el.addEventListener("click", async () => {
            el.disabled = true;
            showGlobalAlert("");
            try {
              await fn();
              await render();
            } catch (err) {
              showGlobalAlert(err.message);
              el.disabled = false;
            }
          });
        };

        bindAction("btn-connect", () =>
          apiFetch("/api/requests/send", { method: "POST", body: JSON.stringify({ to: targetUser }) })
        );
        bindAction("btn-cancel-req", () =>
          apiFetch("/api/requests/cancel", { method: "POST", body: JSON.stringify({ to: targetUser }) })
        );
        bindAction("btn-accept-req", () =>
          apiFetch("/api/requests/accept", { method: "POST", body: JSON.stringify({ from: targetUser }) })
        );
        bindAction("btn-reject-req", () =>
          apiFetch("/api/requests/reject", { method: "POST", body: JSON.stringify({ from: targetUser }) })
        );
        bindAction("btn-remove-conn", () =>
          apiFetch(`/api/connections/${encodeURIComponent(targetUser)}`, { method: "DELETE" })
        );
      } catch (err) {
        root.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      }
    }

    await render();
  }

  // ------------------------------------------------------------------
  // My Network Page
  // ------------------------------------------------------------------
  async function initNetworkPage() {
    if (!requireLoginOrRedirect()) return;
    const container = document.getElementById("network-container");

    async function load() {
      container.innerHTML = `<div class="card loading-box"><span class="spinner"></span> Loading connections...</div>`;
      try {
        const { profiles } = await apiFetch("/api/connections");
        if (!profiles.length) {
          container.innerHTML = `
            <div class="card empty-state" style="grid-column:1/-1;">
              You have no connections yet. Explore <a href="/suggestions">People You May Know</a> or search in the navbar!
            </div>`;
          return;
        }
        container.innerHTML = profiles
          .map(
            (u) => `
            <article class="card stack-form">
              <div class="row-gap">
                <span class="avatar">${escapeHtml(initials(u.name || u.username))}</span>
                <div>
                  <a href="/profile/${encodeURIComponent(u.username)}"><strong>${escapeHtml(u.name)}</strong></a>
                  <div class="muted text-sm">@${escapeHtml(u.username)}</div>
                </div>
              </div>
              <div class="muted text-sm">${escapeHtml(u.programme || "Student")} · Year ${escapeHtml(u.year)}</div>
              <div class="skills-row">
                ${(u.skills || []).slice(0, 4).map((s) => `<span class="skill-pill">${escapeHtml(s)}</span>`).join("")}
              </div>
              <div class="btn-group" style="margin-top:auto;">
                <a href="/profile/${encodeURIComponent(u.username)}" class="btn btn-outline btn-sm">View Profile</a>
                <button type="button" class="btn btn-danger btn-sm remove-conn-btn" data-user="${escapeHtml(u.username)}">Remove</button>
              </div>
            </article>`
          )
          .join("");

        container.querySelectorAll(".remove-conn-btn").forEach((btn) => {
          btn.addEventListener("click", async () => {
            btn.disabled = true;
            btn.textContent = "Removing...";
            try {
              await apiFetch(`/api/connections/${encodeURIComponent(btn.dataset.user)}`, {
                method: "DELETE",
              });
              await load();
            } catch (err) {
              showGlobalAlert(err.message);
              btn.disabled = false;
              btn.textContent = "Remove";
            }
          });
        });
      } catch (err) {
        container.innerHTML = `<div class="alert alert-error" style="grid-column:1/-1;">${escapeHtml(err.message)}</div>`;
      }
    }

    await load();
  }

  // ------------------------------------------------------------------
  // Pending Requests Page
  // ------------------------------------------------------------------
  async function initRequestsPage() {
    if (!requireLoginOrRedirect()) return;
    const incomingEl = document.getElementById("incoming-list");
    const outgoingEl = document.getElementById("outgoing-list");

    async function load() {
      incomingEl.innerHTML = `<div class="loading-box"><span class="spinner"></span> Loading...</div>`;
      outgoingEl.innerHTML = `<div class="loading-box"><span class="spinner"></span> Loading...</div>`;
      try {
        const { incoming, outgoing } = await apiFetch("/api/requests");

        if (!incoming.length) {
          incomingEl.innerHTML = `<p class="muted">No incoming connection requests.</p>`;
        } else {
          incomingEl.innerHTML = incoming
            .map(
              (sender) => `
              <div class="card card-nested row-between">
                <div class="row-gap">
                  <span class="avatar">${escapeHtml(initials(sender))}</span>
                  <a href="/profile/${encodeURIComponent(sender)}"><strong>@${escapeHtml(sender)}</strong></a>
                </div>
                <div class="btn-group">
                  <button type="button" class="btn btn-primary btn-sm req-accept" data-user="${escapeHtml(sender)}">Accept</button>
                  <button type="button" class="btn btn-danger btn-sm req-reject" data-user="${escapeHtml(sender)}">Reject</button>
                </div>
              </div>`
            )
            .join("");
        }

        if (!outgoing.length) {
          outgoingEl.innerHTML = `<p class="muted">No outgoing pending requests.</p>`;
        } else {
          outgoingEl.innerHTML = outgoing
            .map(
              (receiver) => `
              <div class="card card-nested row-between">
                <div class="row-gap">
                  <span class="avatar">${escapeHtml(initials(receiver))}</span>
                  <a href="/profile/${encodeURIComponent(receiver)}"><strong>@${escapeHtml(receiver)}</strong></a>
                </div>
                <button type="button" class="btn btn-outline btn-sm req-cancel" data-user="${escapeHtml(receiver)}">Cancel</button>
              </div>`
            )
            .join("");
        }

        const wire = (selector, endpoint, field) => {
          document.querySelectorAll(selector).forEach((btn) => {
            btn.addEventListener("click", async () => {
              btn.disabled = true;
              showGlobalAlert("");
              try {
                await apiFetch(endpoint, {
                  method: "POST",
                  body: JSON.stringify({ [field]: btn.dataset.user }),
                });
                await load();
              } catch (err) {
                showGlobalAlert(err.message);
                btn.disabled = false;
              }
            });
          });
        };

        wire(".req-accept", "/api/requests/accept", "from");
        wire(".req-reject", "/api/requests/reject", "from");
        wire(".req-cancel", "/api/requests/cancel", "to");
      } catch (err) {
        const msg = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
        incomingEl.innerHTML = msg;
        outgoingEl.innerHTML = msg;
      }
    }

    await load();
  }

  // ------------------------------------------------------------------
  // People You May Know Page
  // ------------------------------------------------------------------
  async function initSuggestionsPage() {
    if (!requireLoginOrRedirect()) return;
    const container = document.getElementById("suggestions-container");

    async function load() {
      container.innerHTML = `<div class="card loading-box" style="grid-column:1/-1;"><span class="spinner"></span> Computing suggestions...</div>`;
      try {
        const [{ suggestions }, reqs] = await Promise.all([
          apiFetch("/api/suggestions?k=12"),
          apiFetch("/api/requests"),
        ]);

        if (!suggestions.length) {
          container.innerHTML = `
            <div class="card empty-state" style="grid-column:1/-1;">
              No 2nd-degree suggestions yet. Search and connect with a few classmates first!
            </div>`;
          return;
        }

        const profiles = await Promise.all(
          suggestions.map((s) =>
            apiFetch(`/api/profile/${encodeURIComponent(s.username)}`)
              .then((r) => r.user)
              .catch(() => ({ username: s.username, name: s.username, programme: "", year: "", skills: [] }))
          )
        );

        const outgoingSet = new Set(reqs.outgoing);
        const incomingSet = new Set(reqs.incoming);

        container.innerHTML = suggestions
          .map((s, idx) => {
            const u = profiles[idx];
            let btnHtml = `<button type="button" class="btn btn-primary btn-sm sugg-connect" data-user="${escapeHtml(u.username)}">Connect</button>`;
            if (outgoingSet.has(u.username)) {
              btnHtml = `<span class="badge badge-muted">Request Sent</span>`;
            } else if (incomingSet.has(u.username)) {
              btnHtml = `<a href="/requests" class="btn btn-outline btn-sm">Respond</a>`;
            }
            return `
              <article class="card stack-form">
                <div class="row-between">
                  <div class="row-gap">
                    <span class="avatar">${escapeHtml(initials(u.name || u.username))}</span>
                    <div>
                      <a href="/profile/${encodeURIComponent(u.username)}"><strong>${escapeHtml(u.name)}</strong></a>
                      <div class="muted text-sm">@${escapeHtml(u.username)}</div>
                    </div>
                  </div>
                  <span class="badge badge-degree-2">${(s.score * 100).toFixed(0)}% match</span>
                </div>
                <div class="muted text-sm">
                  ${s.mutual_count} mutual connection${s.mutual_count === 1 ? "" : "s"}
                  ${u.programme ? ` · ${escapeHtml(u.programme)}` : ""}
                </div>
                <div class="skills-row">
                  ${(u.skills || []).slice(0, 4).map((sk) => `<span class="skill-pill">${escapeHtml(sk)}</span>`).join("")}
                </div>
                <div class="btn-group" style="margin-top:auto;">
                  ${btnHtml}
                  <a href="/profile/${encodeURIComponent(u.username)}" class="btn btn-outline btn-sm">Profile</a>
                </div>
              </article>`;
          })
          .join("");

        container.querySelectorAll(".sugg-connect").forEach((btn) => {
          btn.addEventListener("click", async () => {
            btn.disabled = true;
            btn.textContent = "Sending...";
            showGlobalAlert("");
            try {
              await apiFetch("/api/requests/send", {
                method: "POST",
                body: JSON.stringify({ to: btn.dataset.user }),
              });
              await load();
            } catch (err) {
              showGlobalAlert(err.message);
              btn.disabled = false;
              btn.textContent = "Connect";
            }
          });
        });
      } catch (err) {
        container.innerHTML = `<div class="alert alert-error" style="grid-column:1/-1;">${escapeHtml(err.message)}</div>`;
      }
    }

    await load();
  }

  // ------------------------------------------------------------------
  // Events & Calendar Page
  // ------------------------------------------------------------------
  async function initEventsPage() {
    if (!requireLoginOrRedirect()) return;
    const currentUser = getCurrentUser();

    const today = new Date();
    let viewYear = today.getFullYear();
    let viewMonth = today.getMonth() + 1; // 1..12
    let selectedDate = "";
    let activeType = "";
    let monthDaysCache = {};

    const warningBanner = document.getElementById("event-warning-banner");
    const createCard = document.getElementById("create-event-card");
    const toggleCreateBtn = document.getElementById("toggle-create-event-btn");
    const closeCreateBtn = document.getElementById("close-create-event-btn");
    const cancelCreateBtn = document.getElementById("cancel-create-event-btn");
    const createForm = document.getElementById("create-event-form");
    const createErr = document.getElementById("create-event-error");
    const createSubmit = document.getElementById("create-event-submit");

    const calTitle = document.getElementById("cal-month-title");
    const calGrid = document.getElementById("calendar-grid");
    const calPrev = document.getElementById("cal-prev-btn");
    const calNext = document.getElementById("cal-next-btn");
    const dayHeading = document.getElementById("day-events-heading");
    const dayList = document.getElementById("day-events-list");
    const upcomingList = document.getElementById("upcoming-events-list");

    const MONTH_NAMES = [
      "January", "February", "March", "April", "May", "June",
      "July", "August", "September", "October", "November", "December",
    ];

    function typeBadgeClass(type) {
      if (type === "Hackathon") return "badge-type-hackathon";
      if (type === "Competition") return "badge-type-competition";
      if (type === "Workshop") return "badge-type-workshop";
      if (type === "Seminar") return "badge-type-seminar";
      if (type === "Club Event") return "badge-type-club";
      if (type === "Deadline") return "badge-type-deadline";
      return "badge-muted";
    }

    function formatFriendsGoing(ev) {
      const friends = ev.friends_going_profiles || [];
      if (!friends.length) return "";
      const first = friends[0].name.split(" ")[0] || friends[0].username;
      if (friends.length === 1) return `${first} is going`;
      if (friends.length === 2) {
        const second = friends[1].name.split(" ")[0] || friends[1].username;
        return `${first} and ${second} are going`;
      }
      const others = friends.length - 1;
      return `${first} and ${others} friends are going`;
    }

    function showWarning(warnings) {
      if (!warnings || !warnings.length) {
        warningBanner.classList.add("hidden");
        warningBanner.textContent = "";
        return;
      }
      warningBanner.textContent = `Schedule warning: ${warnings.join(" ")}`;
      warningBanner.classList.remove("hidden");
    }

    function renderEventCard(ev, compact = false) {
      const friendsText = formatFriendsGoing(ev);
      const isOrganiser = ev.organiser === currentUser;
      const regBtn = ev.is_registered
        ? `<button type="button" class="btn btn-outline btn-sm ev-unregister-btn" data-id="${ev.id}">Registered ✓</button>`
        : `<button type="button" class="btn btn-primary btn-sm ev-register-btn" data-id="${ev.id}">Register</button>`;
      const delBtn = isOrganiser
        ? `<button type="button" class="btn btn-danger btn-sm ev-delete-btn" data-id="${ev.id}">Delete</button>`
        : "";

      return `
        <article class="card ${compact ? "card-nested" : ""} stack-form" style="gap: 0.65rem;">
          <div class="row-between" style="align-items: flex-start;">
            <div>
              <span class="badge ${typeBadgeClass(ev.type)}">${escapeHtml(ev.type)}</span>
              <h3 style="margin: 0.45rem 0 0.15rem; font-size: 1.05rem;">${escapeHtml(ev.title)}</h3>
              <div class="muted text-sm">Organised by <a href="/profile/${encodeURIComponent(ev.organiser)}">@${escapeHtml(ev.organiser)}</a></div>
            </div>
            <div class="btn-group">${regBtn}${delBtn}</div>
          </div>
          ${ev.description ? `<p class="muted text-sm" style="margin: 0;">${escapeHtml(ev.description)}</p>` : ""}
          <div class="event-meta">
            <span>📅 ${escapeHtml(ev.date)} · ${escapeHtml(ev.start_time)}–${escapeHtml(ev.end_time)}</span>
            <span>📍 ${escapeHtml(ev.venue)}</span>
            <span>👥 ${ev.attendee_count} going</span>
          </div>
          ${friendsText ? `<div class="event-friends-line">✨ ${escapeHtml(friendsText)}</div>` : ""}
        </article>`;
    }

    function bindEventButtons(scopeEl) {
      scopeEl.querySelectorAll(".ev-register-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          btn.textContent = "Registering...";
          showGlobalAlert("");
          showWarning([]);
          try {
            const res = await apiFetch(`/api/events/${btn.dataset.id}/register`, { method: "POST" });
            if (res.warnings && res.warnings.length) {
              showWarning(res.warnings);
            } else {
              showGlobalAlert(res.message, "success");
            }
            await refreshAll();
          } catch (err) {
            showGlobalAlert(err.message);
            btn.disabled = false;
            btn.textContent = "Register";
          }
        });
      });

      scopeEl.querySelectorAll(".ev-unregister-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          btn.textContent = "Updating...";
          showGlobalAlert("");
          try {
            const res = await apiFetch(`/api/events/${btn.dataset.id}/unregister`, { method: "POST" });
            showGlobalAlert(res.message, "success");
            await refreshAll();
          } catch (err) {
            showGlobalAlert(err.message);
            btn.disabled = false;
            btn.textContent = "Registered ✓";
          }
        });
      });

      scopeEl.querySelectorAll(".ev-delete-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          btn.textContent = "Deleting...";
          showGlobalAlert("");
          try {
            await apiFetch(`/api/events/${btn.dataset.id}`, { method: "DELETE" });
            showGlobalAlert("Event deleted.", "success");
            await refreshAll();
          } catch (err) {
            showGlobalAlert(err.message);
            btn.disabled = false;
            btn.textContent = "Delete";
          }
        });
      });
    }

    function renderSelectedDay() {
      if (!selectedDate) {
        dayHeading.textContent = "Select a date";
        dayList.innerHTML = `<p class="muted text-sm">Click any highlighted date on the calendar to inspect that day's schedule.</p>`;
        return;
      }
      const list = monthDaysCache[selectedDate] || [];
      dayHeading.textContent = `Events on ${selectedDate}`;
      if (!list.length) {
        dayList.innerHTML = `<p class="muted text-sm">No events scheduled on ${escapeHtml(selectedDate)}.</p>`;
        return;
      }
      dayList.innerHTML = list.map((ev) => renderEventCard(ev, true)).join("");
      bindEventButtons(dayList);
    }

    async function loadCalendar() {
      calTitle.textContent = `${MONTH_NAMES[viewMonth - 1]} ${viewYear}`;
      calGrid.innerHTML = `<div class="loading-box" style="grid-column: 1 / -1;"><span class="spinner"></span> Loading calendar...</div>`;
      try {
        const data = await apiFetch(`/api/events/calendar?year=${viewYear}&month=${viewMonth}`);
        monthDaysCache = data.days || {};

        const firstWeekday = new Date(viewYear, viewMonth - 1, 1).getDay();
        const daysInMonth = new Date(viewYear, viewMonth, 0).getDate();
        const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;

        let html = "";
        for (let i = 0; i < firstWeekday; i++) {
          html += `<div class="cal-cell cal-empty" aria-hidden="true"></div>`;
        }
        for (let d = 1; d <= daysInMonth; d++) {
          const dateKey = `${viewYear}-${String(viewMonth).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
          const evs = monthDaysCache[dateKey] || [];
          const dotsCount = Math.min(evs.length, 3);
          const dotsHtml = Array.from({ length: dotsCount }, () => `<span class="cal-dot"></span>`).join("");
          const classes = [
            "cal-cell",
            dateKey === todayStr ? "cal-today" : "",
            dateKey === selectedDate ? "cal-selected" : "",
          ].filter(Boolean).join(" ");

          html += `
            <button type="button" class="${classes}" data-date="${dateKey}">
              <span>${d}</span>
              <span class="cal-dots">${dotsHtml}</span>
            </button>`;
        }
        calGrid.innerHTML = html;

        calGrid.querySelectorAll("[data-date]").forEach((btn) => {
          btn.addEventListener("click", () => {
            selectedDate = btn.dataset.date;
            calGrid.querySelectorAll(".cal-cell").forEach((c) => c.classList.toggle("cal-selected", c === btn));
            renderSelectedDay();
          });
        });

        renderSelectedDay();
      } catch (err) {
        calGrid.innerHTML = `<div class="alert alert-error" style="grid-column: 1 / -1;">${escapeHtml(err.message)}</div>`;
      }
    }

    async function loadUpcoming() {
      upcomingList.innerHTML = `<div class="card loading-box"><span class="spinner"></span> Loading upcoming events...</div>`;
      try {
        const q = activeType ? `&type=${encodeURIComponent(activeType)}` : "";
        const data = await apiFetch(`/api/events/upcoming?limit=30${q}`);
        const list = data.events || [];
        if (!list.length) {
          upcomingList.innerHTML = `<div class="card empty-state">No upcoming events match this filter.</div>`;
          return;
        }
        upcomingList.innerHTML = list.map((ev) => renderEventCard(ev, false)).join("");
        bindEventButtons(upcomingList);
      } catch (err) {
        upcomingList.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      }
    }

    async function refreshAll() {
      await Promise.all([loadCalendar(), loadUpcoming()]);
    }

    calPrev.addEventListener("click", () => {
      viewMonth -= 1;
      if (viewMonth < 1) {
        viewMonth = 12;
        viewYear -= 1;
      }
      selectedDate = "";
      loadCalendar();
    });

    calNext.addEventListener("click", () => {
      viewMonth += 1;
      if (viewMonth > 12) {
        viewMonth = 1;
        viewYear += 1;
      }
      selectedDate = "";
      loadCalendar();
    });

    document.querySelectorAll("#event-type-filters [data-type]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeType = btn.dataset.type || "";
        document
          .querySelectorAll("#event-type-filters [data-type]")
          .forEach((b) => b.classList.toggle("active", b === btn));
        loadUpcoming();
      });
    });

    const toggleCreate = (show) => {
      createCard.classList.toggle("hidden", !show);
      createErr.classList.add("hidden");
    };
    toggleCreateBtn.addEventListener("click", () => toggleCreate(createCard.classList.contains("hidden")));
    closeCreateBtn.addEventListener("click", () => toggleCreate(false));
    cancelCreateBtn.addEventListener("click", () => toggleCreate(false));

    createForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      createErr.classList.add("hidden");
      createSubmit.disabled = true;
      createSubmit.textContent = "Publishing...";
      try {
        const fd = new FormData(createForm);
        const payload = {
          title: fd.get("title"),
          type: fd.get("type"),
          date: fd.get("date"),
          start_time: fd.get("start_time"),
          end_time: fd.get("end_time"),
          venue: fd.get("venue"),
          description: fd.get("description"),
        };
        const res = await apiFetch("/api/events", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        createForm.reset();
        toggleCreate(false);
        const createdDate = res.event.date;
        const [y, m] = createdDate.split("-").map(Number);
        viewYear = y;
        viewMonth = m;
        selectedDate = createdDate;
        showGlobalAlert(`Created '${res.event.title}'.`, "success");
        await refreshAll();
      } catch (err) {
        createErr.textContent = err.message;
        createErr.classList.remove("hidden");
      } finally {
        createSubmit.disabled = false;
        createSubmit.textContent = "Publish Event";
      }
    });

    await refreshAll();
  }

  document.addEventListener("DOMContentLoaded", initNavbar);

  return {
    initAuthPage,
    initLandingPage,
    initFeedPage,
    initProfilePage,
    initNetworkPage,
    initRequestsPage,
    initSuggestionsPage,
    initEventsPage,
  };
})();
