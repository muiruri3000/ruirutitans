(function () {
  if (
    window.trustedTypes &&
    window.trustedTypes.createPolicy &&
    !window.trustedTypes.defaultPolicy
  ) {
    window.trustedTypes.createPolicy("default", {
      createHTML: function (html) {
        if (
          /<(?:script|iframe|object|embed)\b/i.test(html) ||
          /\bon[a-z]+\s*=/i.test(html) ||
          /javascript\s*:/i.test(html)
        ) {
          throw new TypeError("Blocked unsafe HTML");
        }
        return html;
      },
      createScriptURL: function (url) {
        var parsed = new URL(url, window.location.origin);
        if (parsed.origin === window.location.origin) return url;
        throw new TypeError("Blocked untrusted script URL");
      },
    });
  }

  var fontLinks = document.querySelectorAll('link[data-async-font="1"]');
  for (var i = 0; i < fontLinks.length; i++) {
    fontLinks[i].setAttribute("rel", "stylesheet");
  }

  // Apply saved or system appearance theme before React mounts to prevent hydration flash & non-composited transitions
  try {
    var savedTheme = window.localStorage && window.localStorage.getItem("titans_theme");
    var resolvedTheme =
      savedTheme === "light" || savedTheme === "dark"
        ? savedTheme
        : window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches
        ? "light"
        : "dark";
    document.documentElement.setAttribute("data-theme", resolvedTheme);
    document.documentElement.style.colorScheme = resolvedTheme;
    if (resolvedTheme === "light") {
      document.documentElement.classList.add("light-mode");
    } else {
      document.documentElement.classList.remove("light-mode");
    }
  } catch (_e) {}

  // Parallelize initial tournament & homepage API fetch with bundle download
  // and immediately preload the live LCP hero image in responsive WebP format.
  if (window.fetch) {
    window.__TITANS_INITIAL_STATE_PROMISE__ = window
      .fetch("/api/state/", {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      })
      .then(function (res) {
        return res && res.ok ? res.json() : null;
      })
      .then(function (data) {
        try {
          var firstImg =
            data &&
            data.homepage &&
            Array.isArray(data.homepage.carousel) &&
            data.homepage.carousel[0] &&
            data.homepage.carousel[0].image;
          if (
            typeof firstImg === "string" &&
            firstImg.indexOf("/media/") === 0 &&
            !/\.svg(?:$|\?)/i.test(firstImg)
          ) {
            var sep = firstImg.indexOf("?") === -1 ? "?" : "&";
            var heroUrl = firstImg + sep + "w=960&fmt=webp";
            var link = document.createElement("link");
            link.rel = "preload";
            link.as = "image";
            link.href = heroUrl;
            link.setAttribute("fetchpriority", "high");
            document.head.appendChild(link);
          }
        } catch (_e) {}
        return data;
      })
      .catch(function () {
        return null;
      });
  }
})();
