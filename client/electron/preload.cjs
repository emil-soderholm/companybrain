// Toimii siltana React-käyttöliittymän ja Electronin pääprosessin välillä.
// Tarjoaa käyttöliittymälle rajatut API-toiminnot IPC:n kautta.

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("companyBrainAPI", {
  getHealth: (requestId) =>
    ipcRenderer.invoke("company-brain:get-health", requestId),
  searchCustomers: (requestId, query) =>
    ipcRenderer.invoke("company-brain:search-customers", requestId, query),
  searchLaptops: (requestId, query) =>
    ipcRenderer.invoke("company-brain:search-laptops", requestId, query),
  getLaptopDetails: (requestId, deviceId) =>
    ipcRenderer.invoke("company-brain:get-laptop-details", requestId, deviceId),
  cancelRequest: (requestId) => {
    ipcRenderer.send("company-brain:cancel-request", requestId);
  },
});
