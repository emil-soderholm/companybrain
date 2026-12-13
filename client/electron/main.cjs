// Käynnistää Electron-sovelluksen ja hallitsee sovellusikkunaa.
// Vastaanottaa IPC-pyynnöt ja välittää ne backendille.
// Tarkistaa pyyntöjen turvallisuuden ja käsittelee aikakatkaisut.

const { app, BrowserWindow, ipcMain, shell } = require("electron");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const rendererPath = path.join(__dirname, "../dist/index.html");
const rendererUrl = pathToFileURL(rendererPath).href;
const loopbackHosts = new Set(["localhost", "127.0.0.1", "[::1]"]);
// Pyyntökartta rajaa peruutuksen saman sovellusikkunan pyyntöihin.
const requestsByRenderer = new Map();
const requestTimeoutMs = 10_000;
const askTimeoutMs = 60_000;

function getApiBaseUrl(value) {
  const rawUrl = value?.trim() ?? "";
  if (!/^https?:\/\/[^\s/@?#\\]+\/api\/?$/.test(rawUrl)) return null;

  const url = URL.parse(rawUrl);
  // HTTP sallitaan paikallisessa kehityksessä ja kurssipalvelimen täsmäosoitteella.
  const isCourseApiUrl = rawUrl === "http://vamk.net:33019/api";
  if (!url || (url.protocol !== "https:"
    && !isCourseApiUrl
    && (app.isPackaged || !loopbackHosts.has(url.hostname)))) {
    return null;
  }

  return new URL("/api/", url.origin);
}

// Viten sivun voi avata vain paketoimattomassa sovelluksessa omalta koneelta.
function getDevUrl(value) {
  if (!value) return null;

  const rawUrl = value.trim();
  const url = URL.parse(rawUrl);
  if (app.isPackaged || !/^http:\/\/[^\s/@?#\\]+\/?$/.test(rawUrl)
    || !url || !loopbackHosts.has(url.hostname) || url.port !== "5173") {
    throw new Error("ELECTRON_START_URL must be an unpackaged loopback Vite URL on port 5173.");
  }
  return url.href;
}

// Hyväksyy IPC-kutsut vain rekisteröidystä ikkunasta ja sen omasta pääkehyksestä.
function getRendererRequests(event) {
  const requests = requestsByRenderer.get(event.sender);
  const frame = event.senderFrame;
  if (requests && frame && frame === event.sender.mainFrame && frame.url === rendererUrl) {
    return requests;
  }
  return null;
}

function isRequestId(value) {
  return typeof value === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(value);
}

function searchPath(resource, query) {
  if (typeof query !== "string" || query.length > 200 || [...query].length > 100) {
    return null;
  }
  return `${resource}?${new URLSearchParams({ q: query })}`;
}

// Rajaa IPC:n ohjehaun julkaistuihin oppaisiin.
function guideSearchPath(query) {
  if (typeof query !== "string" || query.length > 200 || [...query].length > 100) return null;
  const params = new URLSearchParams({ status: "published" });
  if (query.trim()) params.set("q", query.trim());
  return `guides?${params}`;
}

// Estää tunnistetta muuttamasta API-polkua myös URL:n purkamisen jälkeen.
function detailsPath(resource, recordId) {
  if (typeof recordId !== "string" || recordId.length > 128 || !recordId.isWellFormed()) {
    return null;
  }
  const id = recordId.trim();
  if (!id || id === "." || id === ".." || /[/\\%\x00-\x1f\x7f]/.test(id)) {
    return null;
  }
  return `${resource}/${encodeURIComponent(id)}`;
}

function transportError(kind, message, status) {
  return { kind: "transport-error", status, error: { kind, message } };
}

// Välittää vain Ask-rajapinnan tarvitsemat kentät.
function askRequest(input) {
  if (!input || typeof input !== "object" || typeof input.question !== "string"
    || input.question.length > 2000) return null;

  const question = input.question.trim();
  const asOf = input.as_of;
  if (!question || [...question].length > 1000
    || (asOf != null && (typeof asOf !== "string" || asOf.length > 64))) return null;

  return {
    path: "ask",
    init: {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, as_of: asOf }),
    },
    timeoutMs: askTimeoutMs,
  };
}

// Renderer valitsee nimetyn operaation. Pääprosessi muodostaa varsinaisen API-polun.
function registerApiHandlers(apiBaseUrl) {
  const routes = {
    "company-brain:get-health": () => "health",
    "company-brain:search-customers": (query) => searchPath("customers", query),
    "company-brain:get-customer-details": (customerId) => detailsPath("customers", customerId),
    "company-brain:search-laptops": (query) => searchPath("laptops", query),
    "company-brain:get-laptop-details": (deviceId) => detailsPath("laptops", deviceId),
    "company-brain:search-guides": guideSearchPath,
    "company-brain:get-guide-details": (guideRef, version) => {
      if (typeof guideRef !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(guideRef)) return null;
      const path = detailsPath("guides", guideRef);
      if (version === null) return path;
      return typeof version === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(version)
        ? `${path}?${new URLSearchParams({ version })}`
        : null;
    },
    "company-brain:ask": askRequest,
    "company-brain:get-ticket-details": (ticketId) => (
      typeof ticketId === "string" && /^HD-\d{1,32}$/.test(ticketId) ? `tickets/${ticketId}` : null
    ),
    "company-brain:get-loan-inventory": () => "loan-inventory",
  };

  for (const [channel, getPath] of Object.entries(routes)) {
    ipcMain.handle(channel, async (event, requestId, ...args) => {
      const requests = getRendererRequests(event);
      if (!requests) {
        return transportError("invalid-response", "The API request sender is not authorized.");
      }

      const route = args.length === getPath.length ? getPath(...args) : null;
      if (!isRequestId(requestId) || !route || requests.has(requestId)) {
        return transportError("invalid-response", "Invalid API request arguments or duplicate request ID.");
      }
      if (!apiBaseUrl) {
        return transportError("invalid-response", "Set COMPANYBRAIN_API_BASE_URL to an approved URL ending in /api.");
      }

      const controller = new AbortController();
      requests.set(requestId, controller);
      const { path, init, timeoutMs } = typeof route === "string" ? { path: route } : route;
      const timer = setTimeout(() => controller.abort("timeout"), timeoutMs ?? requestTimeoutMs);
      let response;

      try {
        response = await fetch(new URL(path, apiBaseUrl), {
          ...init,
          redirect: "manual",
          signal: controller.signal,
        });
        const text = await response.text();
        controller.signal.throwIfAborted();

        let data;
        try {
          data = JSON.parse(text);
        } catch {
          if (response.ok) {
            return transportError("invalid-response", "The API returned invalid JSON.", response.status);
          }
          data = text;
        }

        return { kind: response.ok ? "success" : "http-error", status: response.status, data };
      } catch {
        if (controller.signal.reason === "timeout") {
          return transportError("timeout", "The API request timed out.", response?.status);
        }
        if (controller.signal.aborted) {
          return transportError("cancelled", "The API request was cancelled.", response?.status);
        }
        return transportError("network", "Could not complete the API request.", response?.status);
      } finally {
        clearTimeout(timer);
        requests.delete(requestId);
      }
    });
  }

  ipcMain.on("company-brain:cancel-request", (event, requestId, ...args) => {
    const requests = getRendererRequests(event);
    if (args.length === 0 && isRequestId(requestId)) {
      requests?.get(requestId)?.abort();
    }
  });

  // Sallii vain sopimus-PDF:n avaamisen määritetystä API-osoitteesta.
  ipcMain.handle("company-brain:open-agreement-pdf", async (event, agreementId, ...args) => {
    if (!getRendererRequests(event) || !apiBaseUrl || args.length !== 0
      || typeof agreementId !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(agreementId)) {
      return false;
    }

    try {
      await shell.openExternal(new URL(`agreements/${agreementId}/pdf`, apiBaseUrl).href);
      return true;
    } catch {
      return false;
    }
  });

  // Ulkoiset ohjeviitteet avataan vain oletusselaimessa.
  ipcMain.handle("company-brain:open-guide-link", async (event, href, ...args) => {
    if (!getRendererRequests(event) || args.length !== 0 || typeof href !== "string"
      || href.length > 2048 || !/^https?:\/\/[^\s\\]+$/i.test(href)) return false;

    const url = URL.parse(href);
    if (!url || url.username || url.password) return false;

    try {
      await shell.openExternal(url.href);
      return true;
    } catch {
      return false;
    }
  });
}

// Vite-tila käyttää selaimen pyyntöjä. Paikallinen build saa rajatun preload-sillan.
function createWindow(devUrl) {
  const win = new BrowserWindow({
    width: 1280,
    height: 820,
    title: "Company Brain — Ember Island IT Services",
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      ...(devUrl ? {} : { preload: path.join(__dirname, "preload.cjs") }),
    },
  });

  const contents = win.webContents;
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  contents.on("will-frame-navigate", (event) => event.preventDefault());
  contents.on("will-redirect", (event) => event.preventDefault());

  if (!devUrl) {
    const requests = new Map();
    requestsByRenderer.set(contents, requests);
    const cancelRequests = () => {
      for (const controller of requests.values()) controller.abort();
    };
    contents.on("did-start-navigation", (details) => {
      if (details.isMainFrame && (!details.isSameDocument || details.url !== rendererUrl)) {
        cancelRequests();
      }
    });
    contents.on("render-process-gone", cancelRequests);
    contents.once("destroyed", () => {
      requestsByRenderer.delete(contents);
      cancelRequests();
    });
  }

  const load = devUrl ? win.loadURL(devUrl) : win.loadFile(rendererPath);
  load.catch(() => console.error("Could not load the Company Brain renderer."));
}

app.whenReady().then(() => {
  const devUrl = getDevUrl(process.env.ELECTRON_START_URL);
  registerApiHandlers(getApiBaseUrl(process.env.COMPANYBRAIN_API_BASE_URL));
  createWindow(devUrl);
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow(devUrl);
    }
  });
}).catch((error) => {
  console.error(error.message);
  app.quit();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
