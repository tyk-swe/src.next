// Optional exercise for the local benchmark page. Sample at the next frame
// after each scroll, so a request alone cannot count as a completed movement.
const delayMs = Number(document.currentScript.dataset.delayMs);
window.addEventListener("load", async () => {
  const nextFrame = () => new Promise(resolve => requestAnimationFrame(resolve));
  await nextFrame();
  await nextFrame();
  if (delayMs > 0) await new Promise(resolve => setTimeout(resolve, delayMs));
  // On Nougat an external navigation can finish layout before Android
  // assigns a height to the tab. Never record stationary samples as scrolls.
  const root = document.scrollingElement;
  let viewportWaitFrames = 0;
  const travel = () => Math.min(4 * root.clientHeight, root.scrollHeight - root.clientHeight);
  while (document.hidden || root.clientWidth === 0 || travel() < 64) {
    await nextFrame();
    viewportWaitFrames++;
  }
  const distance = travel();
  const positions = [scrollY];
  const intervals = [];
  let previous = await nextFrame();
  for (let i = 1; i <= 64; ++i) {
    if (document.hidden) return;
    const fraction = Math.min(i, 64 - i) / 32;
    scrollTo(0, Math.round(distance * fraction));
    const now = await nextFrame();
    intervals.push(now - previous);
    positions.push(scrollY);
    previous = now;
  }
  await fetch("scroll", {
    method: "POST",
    body: JSON.stringify({distance, positions, intervals, viewportWaitFrames}),
  });
}, {once: true});
