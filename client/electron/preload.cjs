// Toimii siltana React-käyttöliittymän ja Electronin pääprosessin välillä.
// Tarjoaa käyttöliittymälle rajatut API-toiminnot IPC:n kautta.

const { contextBridge, ipcRenderer } = require("electron");

// Näyttää Reactille nimetyt metodit antamatta sille suoraa pääsyä ipcRendereriin.
contextBridge.exposeInMainWorld("companyBrainAPI", {
  getHealth: (requestId) =>
    ipcRenderer.invoke("company-brain:get-health", requestId),
  searchCustomers: (requestId, query) =>
    ipcRenderer.invoke("company-brain:search-customers", requestId, query),
  getCustomerDetails: (requestId, customerId) =>
    ipcRenderer.invoke("company-brain:get-customer-details", requestId, customerId),
  openAgreementPdf: (agreementId) =>
    ipcRenderer.invoke("company-brain:open-agreement-pdf", agreementId),
  searchLaptops: (requestId, query) =>
    ipcRenderer.invoke("company-brain:search-laptops", requestId, query),
  getLaptopDetails: (requestId, deviceId) =>
    ipcRenderer.invoke("company-brain:get-laptop-details", requestId, deviceId),
  searchGuides: (requestId, query) =>
    ipcRenderer.invoke("company-brain:search-guides", requestId, query),
  getGuideDetails: (requestId, guideRef, version) =>
    ipcRenderer.invoke("company-brain:get-guide-details", requestId, guideRef, version),
  askCompanyBrain: (requestId, payload) =>
    ipcRenderer.invoke("company-brain:ask", requestId, payload),
  getTicketDetails: (requestId, ticketId) =>
    ipcRenderer.invoke("company-brain:get-ticket-details", requestId, ticketId),
  getLoanInventory: (requestId) =>
    ipcRenderer.invoke("company-brain:get-loan-inventory", requestId),
  openGuideLink: (href) =>
    ipcRenderer.invoke("company-brain:open-guide-link", href),
  cancelRequest: (requestId) => {
    ipcRenderer.send("company-brain:cancel-request", requestId);
  },
});
