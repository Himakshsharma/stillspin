// Records a few seconds with the camera of this device and hands the file to the app.
const TYPES = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"];
// Blade edges need more detail than a video call does.
const BITS_PER_SECOND = 10_000_000;

export default function ({ data, parentElement, setTriggerValue }) {
  const find = (selector) => parentElement.querySelector(selector);
  const { words, seconds } = data;
  const [view, video, clock, message, main, close] =
    [".view", "video", "output", ".message", ".main", ".close"].map(find);
  // The page is drawn again after every click elsewhere. The open camera must survive that.
  const camera = (parentElement.camera ??= { stream: null, busy: false });

  function show() {
    const open = camera.stream !== null;
    view.hidden = !open;
    close.hidden = !open || camera.busy;
    main.disabled = camera.busy;
    main.textContent = open ? words.record : words.open;
    close.textContent = words.close;
  }

  function stop() {
    camera.stream?.getTracks().forEach((track) => track.stop());
    camera.stream = null;
    camera.busy = false;
    video.srcObject = null;
    clock.textContent = "";
    show();
  }

  async function openCamera() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      message.textContent = words.unsupported;
      return;
    }
    main.disabled = true;
    try {
      camera.stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 60 } },
      });
    } catch {
      message.textContent = words.refused;
      show();
      return;
    }
    video.srcObject = camera.stream;
    await video.play();
    const fps = Math.round(camera.stream.getVideoTracks()[0].getSettings().frameRate ?? 0);
    message.textContent = fps ? words.rate.replace("{fps}", fps) : "";
    show();
  }

  function record() {
    const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(camera.stream, { mimeType, videoBitsPerSecond: BITS_PER_SECOND });
    const pieces = [];
    const started = performance.now();
    const timer = setInterval(() => {
      clock.textContent = `${Math.max(0, seconds - (performance.now() - started) / 1000).toFixed(1)} s`;
    }, 100);
    recorder.ondataavailable = (event) => pieces.push(event.data);
    recorder.onstop = () => {
      clearInterval(timer);
      const complete = camera.busy;
      stop();
      if (!complete) return;
      message.textContent = words.sending;
      const reader = new FileReader();
      reader.onload = () => setTriggerValue("clip", reader.result.split(",")[1]);
      reader.readAsDataURL(new Blob(pieces, { type: recorder.mimeType }));
    };
    camera.busy = true;
    show();
    recorder.start();
    setTimeout(() => { if (recorder.state === "recording") recorder.stop(); }, seconds * 1000);
  }

  main.onclick = () => (camera.stream ? record() : openCamera());
  close.onclick = stop;
  show();
  return stop;
}
