(() => {
  const VIDEO_PLATFORM_HOSTS = [
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "tiktok.com",
    "vimeo.com",
    "dailymotion.com",
    "facebook.com",
    "fb.watch",
    "twitter.com",
    "x.com",
    "twitch.tv",
    "reddit.com",
  ];

  function isVideoPlatformPage() {
    const host = window.location.hostname.toLowerCase();
    return VIDEO_PLATFORM_HOSTS.some((dom) => host === dom || host.endsWith(`.${dom}`));
  }

  function getDirectVideoSrc(video) {
    if (!video) return "";
    const candidates = [video.currentSrc, video.src];
    const sourceEl = video.querySelector("source[src]");
    if (sourceEl) candidates.push(sourceEl.src);

    for (const src of candidates) {
      if (src && (src.startsWith("http://") || src.startsWith("https://"))) {
        return src;
      }
    }
    return "";
  }

  function findPostPermalink(video) {
    if (!video) return "";
    const host = window.location.hostname.toLowerCase();

    // 1. X / Twitter: find the tweet's /status/<id> link inside the enclosing tweet article
    if (host.includes("x.com") || host.includes("twitter.com")) {
      if (/\/status\/\d+/.test(window.location.pathname)) {
        return window.location.href;
      }
      const tweet = video.closest('article[data-testid="tweet"], article');
      if (tweet) {
        const statusLink = tweet.querySelector('a[href*="/status/"]');
        if (statusLink && statusLink.href) {
          return statusLink.href.split("/photo/")[0].split("/video/")[0];
        }
      }
    }

    // 2. Instagram: find /reel/ or /p/ link inside enclosing article/container
    if (host.includes("instagram.com")) {
      if (/\/(reel|reels|p|tv)\//.test(window.location.pathname)) {
        return window.location.href;
      }
      const container = video.closest("article, div[role='presentation']") || video.parentElement?.parentElement?.parentElement;
      if (container) {
        const postLink = container.querySelector('a[href*="/reel/"], a[href*="/p/"], a[href*="/tv/"]');
        if (postLink && postLink.href) return postLink.href;
      }
    }

    // 3. Reddit: find shreddit-post permalink or /comments/ link
    if (host.includes("reddit.com")) {
      if (/\/comments\//.test(window.location.pathname)) {
        return window.location.href;
      }
      const post = video.closest("shreddit-post, [data-testid='post-container'], article");
      if (post) {
        const permalink = post.getAttribute("permalink");
        if (permalink) return new URL(permalink, window.location.origin).href;
        const link = post.querySelector('a[href*="/comments/"]');
        if (link && link.href) return link.href;
      }
    }

    // 4. YouTube: watch/shorts page or home-feed preview card
    if (host.includes("youtube.com") || host.includes("youtu.be")) {
      if (/^\/(watch|shorts)/.test(window.location.pathname)) {
        return window.location.href;
      }
      const card = video.closest("ytd-rich-item-renderer, ytd-video-renderer, ytd-grid-video-renderer, ytd-reel-video-renderer");
      if (card) {
        const ytLink = card.querySelector('a#thumbnail[href*="/watch"], a[href*="/shorts/"], a[href*="/watch?v="]');
        if (ytLink && ytLink.href) return ytLink.href;
      }
    }

    // 5. TikTok: feed card /video/ link
    if (host.includes("tiktok.com")) {
      if (/\/video\/\d+/.test(window.location.pathname)) {
        return window.location.href;
      }
      const card = video.closest('[data-e2e="recommend-list-item-container"], div');
      if (card) {
        const ttLink = card.querySelector('a[href*="/video/"]');
        if (ttLink && ttLink.href) return ttLink.href;
      }
    }

    // 6. Facebook: /reel/ or /videos/ link
    if (host.includes("facebook.com") || host.includes("fb.watch")) {
      if (/\/(reel|videos|watch)/.test(window.location.pathname)) {
        return window.location.href;
      }
      const post = video.closest('[role="article"], div');
      if (post) {
        const fbLink = post.querySelector('a[href*="/reel/"], a[href*="/videos/"], a[href*="fb.watch"]');
        if (fbLink && fbLink.href) return fbLink.href;
      }
    }

    return "";
  }

  function resolveVideoUrl(video) {
    const directSrc = getDirectVideoSrc(video);

    if (isVideoPlatformPage()) {
      const permalink = findPostPermalink(video);
      if (permalink) return permalink;
      if (directSrc) return directSrc;
      return window.location.href;
    }

    return directSrc || window.location.href;
  }

  let activeVideo = null;
  let hostEl = null;
  let btnEl = null;
  let hideTimer = null;
  let hasCustomPos = false;
  let isDragging = false;
  let dragMoved = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let startLeft = 0;
  let startTop = 0;

  function ensureOverlay() {
    if (hostEl) return;

    hostEl = document.createElement("div");
    hostEl.style.position = "fixed";
    hostEl.style.zIndex = "2147483647";
    hostEl.style.display = "none";
    hostEl.style.pointerEvents = "auto";

    const shadow = hostEl.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = `
      .dm-float-btn {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 4px 9px;
        background: rgba(7, 9, 15, 0.90);
        color: #00f0ff;
        border: 1px solid #00f0ff;
        border-right: 2px solid #e5ff44;
        font-family: "Bahnschrift", "Segoe UI", sans-serif;
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.5px;
        cursor: grab;
        user-select: none;
        box-shadow: 0 0 8px rgba(0, 240, 255, 0.30);
        clip-path: polygon(5px 0, 100% 0, 100% calc(100% - 5px), calc(100% - 5px) 100%, 0 100%, 0 5px);
        transition: background 0.15s ease, color 0.15s ease;
      }
      .dm-float-btn:hover {
        background: #e5ff44;
        color: #07090f;
        border-color: #e5ff44;
      }
      .dm-float-btn:active {
        cursor: grabbing;
      }
    `;

    btnEl = document.createElement("button");
    btnEl.className = "dm-float-btn";
    btnEl.type = "button";
    btnEl.title = "Click to download • Drag to move";
    btnEl.textContent = "⋮⋮ ⬇ DOWNLOAD";

    btnEl.addEventListener("mouseenter", () => {
      if (hideTimer) clearTimeout(hideTimer);
    });

    btnEl.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      isDragging = true;
      dragMoved = false;
      dragStartX = e.clientX;
      dragStartY = e.clientY;
      const rect = hostEl.getBoundingClientRect();
      startLeft = rect.left;
      startTop = rect.top;
      btnEl.setPointerCapture(e.pointerId);
    });

    btnEl.addEventListener("pointermove", (e) => {
      if (!isDragging) return;
      const dx = e.clientX - dragStartX;
      const dy = e.clientY - dragStartY;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) {
        dragMoved = true;
        hasCustomPos = true;
      }
      if (dragMoved) {
        const nextLeft = Math.max(4, Math.min(window.innerWidth - 115, startLeft + dx));
        const nextTop = Math.max(4, Math.min(window.innerHeight - 30, startTop + dy));
        hostEl.style.left = `${nextLeft}px`;
        hostEl.style.top = `${nextTop}px`;
      }
    });

    btnEl.addEventListener("pointerup", (e) => {
      if (!isDragging) return;
      isDragging = false;
      try {
        btnEl.releasePointerCapture(e.pointerId);
      } catch {
        // Ignore
      }
    });

    btnEl.addEventListener("click", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (dragMoved) {
        dragMoved = false;
        return;
      }

      const targetUrl = resolveVideoUrl(activeVideo);

      btnEl.disabled = true;
      btnEl.textContent = "SENDING...";
      try {
        const res = await chrome.runtime.sendMessage({
          type: "SEND_URL",
          url: targetUrl,
        });
        if (!res?.ok && res?.error) {
          console.warn("[XiphLoad]", res.error);
        }
        btnEl.textContent = res?.ok ? "SENT ✓" : "OFFLINE";
      } catch (err) {
        console.warn("[XiphLoad] sendMessage failed:", err);
        btnEl.textContent = "OFFLINE";
      }

      btnEl.disabled = false;
      setTimeout(() => {
        if (btnEl) btnEl.textContent = "⋮⋮ ⬇ DOWNLOAD";
      }, 2000);
    });

    shadow.appendChild(style);
    shadow.appendChild(btnEl);
    document.documentElement.appendChild(hostEl);
  }

  function positionOverlay(video) {
    if (!hostEl || !video || !document.contains(video)) {
      if (hostEl) hostEl.style.display = "none";
      return;
    }
    const rect = video.getBoundingClientRect();
    if (rect.width < 180 || rect.height < 110 || rect.bottom < 0 || rect.top > window.innerHeight) {
      hostEl.style.display = "none";
      return;
    }

    if (!hasCustomPos) {
      const top = Math.max(8, rect.top + 8);
      const left = Math.max(8, Math.min(window.innerWidth, rect.right) - 155);
      hostEl.style.top = `${top}px`;
      hostEl.style.left = `${left}px`;
    }
    hostEl.style.display = "block";
  }

  function showForVideo(video) {
    if (!(video instanceof HTMLVideoElement)) return;
    const rect = video.getBoundingClientRect();
    if (rect.width < 180 || rect.height < 110) return;

    activeVideo = video;
    ensureOverlay();
    positionOverlay(video);

    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(() => {
      if (activeVideo && activeVideo.paused && hostEl) {
        hostEl.style.display = "none";
      }
    }, 6000);
  }

  document.addEventListener(
    "play",
    (e) => {
      if (e.target instanceof HTMLVideoElement) {
        showForVideo(e.target);
      }
    },
    true
  );

  document.addEventListener(
    "pointerenter",
    (e) => {
      if (e.target instanceof HTMLVideoElement) {
        showForVideo(e.target);
      }
    },
    true
  );

  window.addEventListener(
    "scroll",
    () => {
      if (activeVideo && hostEl && hostEl.style.display === "block") {
        positionOverlay(activeVideo);
      }
    },
    { passive: true }
  );

  window.addEventListener(
    "resize",
    () => {
      if (activeVideo && hostEl && hostEl.style.display === "block") {
        positionOverlay(activeVideo);
      }
    },
    { passive: true }
  );
})();
