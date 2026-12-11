class BharatVoicePcmProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.phase = 0;
    this.sum = 0;
    this.count = 0;
    this.frame = [];
    this.samplesPerFrame = 3200; // 200 ms at 16 kHz
  }

  process(inputs, outputs) {
    const channels = inputs[0] || [];
    const outputChannels = outputs[0] || [];
    for (const output of outputChannels) output.fill(0);

    if (!channels.length || !channels[0].length) return true;
    const frameCount = channels[0].length;
    const ratio = sampleRate / 16000;

    for (let index = 0; index < frameCount; index += 1) {
      let mixed = 0;
      for (const channel of channels) mixed += channel[index] || 0;
      mixed /= channels.length;

      this.sum += mixed;
      this.count += 1;
      this.phase += 16000;

      if (this.phase >= sampleRate) {
        this.phase -= sampleRate;
        const averaged = this.sum / Math.max(1, this.count);
        const clamped = Math.max(-1, Math.min(1, averaged));
        this.frame.push(clamped < 0 ? clamped * 32768 : clamped * 32767);
        this.sum = 0;
        this.count = 0;

        if (this.frame.length >= this.samplesPerFrame) {
          const pcm = new Int16Array(this.frame.splice(0, this.samplesPerFrame));
          this.port.postMessage({ type: "pcm", buffer: pcm.buffer }, [pcm.buffer]);
        }
      }
    }
    return true;
  }
}

registerProcessor("bharatvoice-pcm16", BharatVoicePcmProcessor);
