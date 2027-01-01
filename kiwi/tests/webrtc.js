// A same-page peer connection uses a generated canvas and no camera,
// microphone, external signaling, STUN or TURN servers.
export async function checkWebRtc(timeoutMs) {
  const a = new RTCPeerConnection({iceServers: []});
  const b = new RTCPeerConnection({iceServers: []});
  const video = document.createElement('video');
  video.playsInline = true;
  video.muted = true;
  const canvas = document.createElement('canvas');
  canvas.width = 160;
  canvas.height = 120;
  const ctx = canvas.getContext('2d');
  let track, timer, draw;
  let stopped = false;
  try {
    track = canvas.captureStream(5).getVideoTracks()[0];
    let fail, complete;
    const result = new Promise((resolve, reject) => {
      fail = reject;
      complete = resolve;
    });
    timer = setTimeout(() => fail(new Error('Loopback timeout')), timeoutMs || 60000);
    function exchange(local, remote) {
      const queue = [];
      local.onicecandidate = ({candidate}) => {
        if (!candidate) return;
        if (!remote.remoteDescription) queue.push(candidate);
        else remote.addIceCandidate(candidate).catch(fail);
      };
      return async () => {
        for (const candidate of queue) await remote.addIceCandidate(candidate);
      };
    }
    const flushA = exchange(a, b);
    const flushB = exchange(b, a);
    b.ontrack = event => {
      video.srcObject = new MediaStream([event.track]);
      video.requestVideoFrameCallback(() => {
        try {
          const buffer = document.createElement('canvas').getContext('2d');
          buffer.drawImage(video, 0, 0);
          const [red, green, blue] = buffer.getImageData(32, 32, 1, 1).data;
          complete(video.videoWidth === 160 && video.videoHeight === 120 &&
                   red < 30 && green > 140 && blue < 30);
        } catch (error) { fail(error); }
      });
      video.play().catch(fail);
    };
    const send = async () => {
      const codecs = RTCRtpSender.getCapabilities('video').codecs;
      const vp8 = codecs.filter(codec => codec.mimeType.toLowerCase() === 'video/vp8');
      if (!vp8.length) throw new Error('No VP8 encoder');
      const source = a.addTransceiver(track, {direction: 'sendonly'});
      source.setCodecPreferences(vp8);
      await a.setLocalDescription(await a.createOffer());
      await b.setRemoteDescription(a.localDescription);
      await flushA();
      await b.setLocalDescription(await b.createAnswer());
      await a.setRemoteDescription(b.localDescription);
      await flushB();
      if (stopped) return;
      let frame = 0;
      draw = setInterval(() => {
        ctx.fillStyle = (++frame & 1) ? '#00ad00' : '#00dc00';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
      }, 200);
    };
    send().catch(fail);
    return await result;
  } finally {
    stopped = true;
    clearTimeout(timer);
    clearInterval(draw);
    if (track) track.stop();
    video.pause();
    video.srcObject = null;
    a.close();
    b.close();
  }
}
