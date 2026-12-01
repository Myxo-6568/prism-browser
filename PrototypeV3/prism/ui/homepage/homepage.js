"use strict";

(() => {
  const form = document.getElementById("search-form");
  const input = document.getElementById("search-input");
  let prismBridge = null;
  let pendingRequest = "";

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const request = input.value.trim();
    if (!request) return;
    if (prismBridge) prismBridge.search(request);
    else pendingRequest = request;
  });

  function applyAppearance(appearance) {
    if (appearance.accent) {
      document.documentElement.style.setProperty("--accent", appearance.accent);
    }
  }

  if (typeof QWebChannel !== "undefined" && typeof qt !== "undefined") {
    new QWebChannel(qt.webChannelTransport, (channel) => {
      prismBridge = channel.objects.prism;
      prismBridge.get_appearance((value) => applyAppearance(JSON.parse(value)));
      prismBridge.appearanceChanged.connect((value) =>
        applyAppearance(JSON.parse(value)));
      if (pendingRequest) prismBridge.search(pendingRequest);
    });
  }

  window.addEventListener("load", () => input.focus());
})();
