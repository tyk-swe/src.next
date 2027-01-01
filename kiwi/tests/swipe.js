// Measure animation callback gaps during a real Android input dispatch.
// Never move the document with script, and don't include idle time while
// the host checks focus or waits for Android's input command to start.
window.addEventListener('load', async () => {
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
  const post = (name, data) => fetch(name, {method: 'POST', body: JSON.stringify(data)});
  const root = document.scrollingElement;
  const ready = () => !document.hidden && root.clientHeight > 0 && root.clientWidth > 0 &&
      root.scrollHeight > root.clientHeight + 64;
  while (!ready()) await frame();

  let released = false;
  let lostFocus = false;
  const start = new Promise(resolve => {
    addEventListener('touchstart', () => resolve(scrollY), {passive: true, once: true});
  });
  addEventListener('touchend', () => { released = true; }, {passive: true, once: true});
  addEventListener('touchcancel', () => { lostFocus = true; }, {passive: true, once: true});
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) lostFocus = true;
  });
  post('viewport', {
    width: Math.round(screen.width * devicePixelRatio),
    height: Math.round(screen.height * devicePixelRatio)
  });

  const positions = [await start];
  const times = [];
  let lastMotion = 0;
  while (times.length < 480 && !lostFocus) {
    const timestamp = await frame();
    times.push(timestamp);
    if (scrollY !== positions[positions.length - 1]) lastMotion = timestamp;
    positions.push(scrollY);
    if (released && lastMotion && timestamp - lastMotion >= 200) break;
    if (released && !lastMotion && timestamp - times[0] >= 1000) break;
  }
  await post('swipe', {positions, times, complete: released && !lostFocus && times.length < 480});
}, {once: true});
