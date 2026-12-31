/** The air over the village: wind, birds by day, crickets by night. Made by the browser itself, so there is no file to load. */
export function createSound() {
  const audio = new AudioContext();
  const out = audio.createGain();
  out.gain.value = 0;
  out.connect(audio.destination);

  const noise = audio.createBuffer(1, audio.sampleRate * 4, audio.sampleRate);
  noise.getChannelData(0).forEach((_, i, all) => (all[i] = Math.random() * 2 - 1));
  const wind = Object.assign(audio.createBufferSource(), { buffer: noise, loop: true });
  const soft = Object.assign(audio.createBiquadFilter(), { type: "lowpass" as const });
  soft.frequency.value = 340;
  const breath = audio.createOscillator();
  breath.frequency.value = 0.07;
  const depth = audio.createGain();
  depth.gain.value = 160;
  breath.connect(depth).connect(soft.frequency);
  const windLevel = audio.createGain();
  windLevel.gain.value = 0.16;
  wind.connect(soft).connect(windLevel).connect(out);
  wind.start();
  breath.start();

  let night = false;
  const call = () => {
    if (audio.state !== "running") return;
    const side = audio.createStereoPanner();
    side.pan.value = Math.random() * 1.6 - 0.8;
    side.connect(out);
    const notes = night ? 9 : 2 + Math.floor(Math.random() * 4);
    const pitch = night ? 4300 : 2100 + Math.random() * 1500;
    for (let i = 0; i < notes; i++) {
      const at = audio.currentTime + i * (night ? 0.055 : 0.13 + Math.random() * 0.05);
      const voice = audio.createOscillator();
      const level = audio.createGain();
      voice.frequency.setValueAtTime(pitch * (night ? 1 : 0.9 + Math.random() * 0.3), at);
      if (!night) voice.frequency.exponentialRampToValueAtTime(pitch * (0.8 + Math.random() * 0.6), at + 0.09);
      level.gain.setValueAtTime(0, at);
      level.gain.linearRampToValueAtTime(night ? 0.012 : 0.03, at + 0.015);
      level.gain.linearRampToValueAtTime(0, at + (night ? 0.04 : 0.1));
      voice.connect(level).connect(side);
      voice.start(at);
      voice.stop(at + 0.12);
      if (i === notes - 1) voice.onended = () => side.disconnect();
    }
  };
  const timer = setInterval(() => Math.random() < (night ? 0.8 : 0.45) && call(), 900);

  return {
    play(on: boolean) {
      if (on) void audio.resume();
      out.gain.setTargetAtTime(on ? 1 : 0, audio.currentTime, 0.5);
    },
    night: (on: boolean) => void (night = on),
    dispose() {
      clearInterval(timer);
      void audio.close();
    },
  };
}
