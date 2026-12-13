const APP = chrome.runtime.getURL("app.html");

chrome.action.onClicked.addListener(() => chrome.tabs.create({ url: APP }));

chrome.runtime.onInstalled.addListener(({ reason }) => {
  if (reason === "install") chrome.tabs.create({ url: APP });
});
