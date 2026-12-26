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
})();
