chrome.runtime.sendMessage('kiwi-check', response => {
  if (chrome.runtime.lastError || response?.title !== 'Kiwi test') return;
  document.documentElement.setAttribute('data-kiwi-mv' + response.version, 'ok');
});
