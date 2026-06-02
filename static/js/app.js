// JavaScript local da interface.
document.addEventListener("submit", (event) => {
  const form = event.target.closest("[data-episode-form]");
  if (!form) {
    return;
  }

  const baseUrl = form.dataset.baseUrl;
  const currentSeason = Number.parseInt(form.dataset.currentSeason || "", 10);
  const temporada = Number.parseInt(form.temporada.value, 10);
  let episodio = Number.parseInt(form.episodio.value, 10);
  if (Number.isInteger(currentSeason) && temporada !== currentSeason) {
    episodio = 1;
  }

  if (!baseUrl || temporada < 1 || episodio < 1) {
    return;
  }

  form.action = `${baseUrl}${temporada}/${episodio}/`;
});

const getFullscreenElement = () =>
  document.fullscreenElement || document.webkitFullscreenElement || null;

const requestFullscreen = (element) => {
  if (element.requestFullscreen) {
    return element.requestFullscreen();
  }
  if (element.webkitRequestFullscreen) {
    return element.webkitRequestFullscreen();
  }
  return Promise.reject(new Error("Fullscreen API indisponivel."));
};

const exitFullscreen = () => {
  if (document.exitFullscreen) {
    return document.exitFullscreen();
  }
  if (document.webkitExitFullscreen) {
    return document.webkitExitFullscreen();
  }
  return Promise.reject(new Error("Fullscreen API indisponivel."));
};

const applyPlayerFullscreenLayout = (container, isActive) => {
  const frame = container.querySelector("iframe[data-superflix-player]");
  const containerStyles = {
    width: "100vw",
    height: "100vh",
    maxWidth: "none",
    maxHeight: "none",
    borderRadius: "0",
    display: "flex",
    alignItems: "stretch",
    justifyContent: "center",
    backgroundColor: "#000",
  };
  const frameStyles = {
    width: "100vw",
    height: "100vh",
    aspectRatio: "auto",
    flex: "1 1 auto",
  };

  Object.entries(containerStyles).forEach(([property, value]) => {
    container.style[property] = isActive ? value : "";
  });
  if (frame) {
    Object.entries(frameStyles).forEach(([property, value]) => {
      frame.style[property] = isActive ? value : "";
    });
  }
};

const updateFullscreenButtons = () => {
  const activeElement = getFullscreenElement();
  document.querySelectorAll("[data-player-fullscreen-button]").forEach((button) => {
    const container = button.closest("[data-player-fullscreen-container]");
    const isActive = Boolean(container && activeElement === container);
    if (container) {
      applyPlayerFullscreenLayout(container, isActive);
    }
    button.textContent = isActive ? "Sair da tela cheia" : "Tela cheia";
    button.setAttribute("aria-pressed", isActive ? "true" : "false");
  });
};

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-player-fullscreen-button]");
  if (!button) {
    return;
  }

  const container = button.closest("[data-player-fullscreen-container]");
  if (!container) {
    return;
  }

  const activeElement = getFullscreenElement();
  const fullscreenAction =
    activeElement === container ? exitFullscreen() : requestFullscreen(container);

  fullscreenAction.catch((error) => {
    console.warn("Nao foi possivel alternar tela cheia do player.", error);
  });
});

document.addEventListener("fullscreenchange", updateFullscreenButtons);
document.addEventListener("webkitfullscreenchange", updateFullscreenButtons);
updateFullscreenButtons();

window.addEventListener("message", (event) => {
  const playerFrame = document.querySelector(
    "[data-superflix-player][data-message-diagnostics='true']",
  );
  if (!playerFrame || !playerFrame.src) {
    return;
  }

  const trustedOrigin = new URL(playerFrame.src).origin;
  if (event.origin !== trustedOrigin) {
    return;
  }
  if (event.source !== playerFrame.contentWindow) {
    return;
  }

  const data = event.data;
  let eventType = typeof data;
  if (data && typeof data === "object" && typeof data.type === "string") {
    eventType = data.type.slice(0, 80);
  }

  console.debug("Mensagem confiavel do player externo recebida.", {
    at: new Date().toISOString(),
    origin: event.origin,
    type: eventType,
  });
});

window.setTimeout(() => {
  document.querySelectorAll("[data-player-start-help]").forEach((element) => {
    element.classList.remove("hidden");
  });
}, 8000);
