chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message !== 'kiwi-check' || sender.id !== chrome.runtime.id) return;
  chrome.action.getTitle({}, title => {
    sendResponse({version: chrome.runtime.getManifest().manifest_version, title});
  });
  return true;
});
