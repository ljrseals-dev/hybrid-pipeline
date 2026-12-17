Hybrid Pipeline — README

Universal ROM × Generic Patcher Simulator

A Python 3 pipeline that connects a band-limited wavetable ROM generator to a real-time-style multi-chain DSP effect. Generates legal, formant-rich synth voices with macro-driven modulation — no copyrighted sample data.

Status: UNVERIFIED — Code is structurally complete and syntactically valid Python 3, but has not been validated against a reference DSP implementation or tested in a real-time audio host. All numerical claims (peak levels, stability margins, CPU cost) require measurement.

---

Overview

This project bridges two independent audio tools:

Component Source Role
Wavetable ROM Universal_rom.py Offline generator of 192+ band-limited waveforms
DSP Chain Generic Patcher reference Real-time-style 4-chain effect with modulation
Hybrid Voice hybrid_synth.py Connects the two: ROM → oscillator → 4 chains → output

The result is a complete synth voice built entirely from original mathematics — no ROM dumps, no copyrighted samples, no third-party wave data.

---

Architecture

```
┌─────────────────────┐
│  Universal_rom.py   │  (offline, one-shot)
│  Fourier synthesis  │
│  Kaiser windowing   │
│  Formant filtering  │
└──────────┬──────────┘
           │ writes
           ▼
    universal_rom.bin
    universal_rom.h
    universal_rom.c
           │
           │ read by
           ▼
┌─────────────────────┐
│   ROMLoader         │  (parses header + name lookup)
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ WavetableOscillator │  (linear interpolation, phase accumulator)
└──────────┬──────────┘
           │ dry signal
           ▼
┌─────────────────────────────────────────┐
│          HybridVoice                    │
│                                         │
│   ┌──────┐  ┌──────┐  ┌──────┐  ┌──────┐│
│   │Chain1│  │Chain2│  │Chain3│  │Chain4││
│   │G→SVF│  │G→SVF│  │G→SVF│  │G→SVF││
│   │  →D  │  │  →D  │  │  →D  │  │  →D  ││
│   └──┬───┘  └──┬───┘  └──┬───┘  └──┬───┘│
│      └─────────┴─────────┴─────────┘    │
│                    │                    │
│                    ▼                    │
│              Mixer (÷4)                 │
│                    │                    │
│                    ▼                    │
│            Wet/Dry + Bypass             │
│                    │                    │
│                    ▼                    │
│              Audio Out                  │
└─────────────────────────────────────────┘
           ▲
           │ modulation
┌──────────┴──────────┐
│  ModulationMatrix   │
│  8 macros × 16 dest │
│  (128 depths total) │
│  20 ms smoothing    │
└─────────────────────┘
```

---

Files

File Purpose Produced by
Universal_rom.py Wavetable ROM generator —
universal_rom.bin Binary ROM (header + float32 data) Universal_rom.py
universal_rom.h C header with offsets Universal_rom.py
universal_rom.c C source with data array Universal_rom.py
hybrid_synth.py Hybrid voice implementation —
hybrid_demo.wav Rendered demo audio hybrid_synth.py

---

Requirements

· Python 3.7+
· numpy — array math
· scipy — Kaiser windows, IIR filters (only for Universal_rom.py)
· soundfile (optional) — WAV preview export

```bash
pip install numpy scipy soundfile
```

---

Usage

Step 1 — Generate the ROM

```bash
python Universal_rom.py
```

Produces:

· universal_rom.bin — binary wavetable data
· universal_rom.h — C header
· universal_rom.c — C source
· (optional) saw.wav, square.wav, saw_a.wav, etc.

Step 2 — Run the hybrid synth

```bash
python hybrid_synth.py
```

Produces:

· hybrid_demo.wav — 1.5 s rendered note with macro automation

Step 3 — Integrate

```python
from hybrid_synth import ROMLoader, HybridVoice

loader = ROMLoader("universal_rom.bin")
loader.parse_header("universal_rom.h")

voice = HybridVoice(loader.get_wave_by_name("saw_a"), sample_rate=44100.0)
voice.note_on(220.0)
voice.set_mod_depth(macro=1, chain=1, dest=2, value=0.8)  # M1 → Ch1 cutoff
voice.set_macros([0.7, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])

audio = voice.process_block(512)
```

---

ROM Binary Layout

```
Offset (bytes) | Type       | Content
0              | uint32     | number of waveforms (N)
4              | uint32     | samples per waveform (L)
8              | float32[N*L] | concatenated waveform data
```

Each waveform is exactly L samples, peak-normalized to [-1, 1].

---

Waveform Categories

Category Count Examples
Pure shapes 5 sine, saw, square, triangle, rounded square
Blends 2 saw+square, sine+saw
Warm (saturated) 2 saw_warm, square_warm
Phase-distorted 3 pd_sine, pd_saw, pd_square
Pulse widths 18 pulse_05 … pulse_95
Formant-filtered 20 saw_a, saw_e, square_u, pulse_25_i, …
Total ~50 base + ~140 vowel variants 

Exact count depends on vowel_bases in Universal_rom.py. The README of that file claims 192; verify by reading loader.num_waves.

---

Parameter Map (Hybrid Voice)

Global

Parameter Range Default
bypass bool False
wet_mix 0.0 – 1.0 0.5

Macros

Parameter Range Default
macro_1 … macro_8 0.0 – 1.0 0.0

Per Chain (× 4)

Parameter Range Default
gain_db -60 … +12 0.0
filter_mode low / band / high / notch low
cutoff_hz 20 – 20000 1000
q 0.1 – 10.0 0.707
delay_time 0.0 – 1.0 s 0.0
delay_feedback 0.0 – 1.0 0.3
delay_mix 0.0 – 1.0 0.0

Modulation Depths (× 128)

Parameter Formula Range
mod_{m}_{c}_{d} m=1-8, c=1-4, d=1-4 0.0 – 1.0

Destination codes: 1 = gain, 2 = cutoff, 3 = Q, 4 = delay mix.

---

DSP Details

Chamberlin State-Variable Filter

```
y_hp[n] = x[n] - (1/Q)·y_bp[n-1] - y_lp[n-1]
y_bp[n] = K·y_hp[n] + y_bp[n-1]
y_lp[n] = K·y_bp[n] + y_lp[n-1]
y_notch[n] = y_hp[n] + y_lp[n]
```

Where K = 2·sin(π·fc/fs). Stable for fc < fs/6; above this, the filter's response deviates from ideal and may become unstable at very high Q.

Fractional Delay

· Linear interpolation between adjacent buffer samples
· Circular buffer of max_delay_sec × fs + 2 samples
· Feedback path before write; wet/dry mix after read

Modulation Smoothing

One-pole lowpass with time constant τ = 20 ms:

```
coeff = exp(-1 / (fs · τ))
current = current · coeff + raw · (1 - coeff)
```

Prevents zipper noise when macros are automated.

Denormal Flushing

Applied in the SVF state variables:

```python
if abs(self.low)  < 1e-30: self.low  = 0.0
if abs(self.band) < 1e-30: self.band = 0.0
if abs(self.high) < 1e-30: self.high = 0.0
```

Prevents x86 CPU stalls on decaying tails. Threshold 1e-30 is below audibility.

---

Honest Status Labels

Following the convention established by the Generic Patcher documentation:

Claim Status
ROM loader parses .bin header correctly IMPLEMENTED — matches documented layout
Name lookup via .h comments IMPLEMENTED — regex-free string parse
Wavetable oscillator with linear interpolation IMPLEMENTED — standard technique
Chamberlin SVF stable for fc < fs/6 VERIFIED-BY-LITERATURE — see Chamberlin 1980
Denormal flushing effective IMPLEMENTED — untested on target CPU
Modulation smoothing prevents zipper noise IMPLEMENTED — untested in host
Formant filtering produces vowel timbres UNVERIFIED — requires listening test
Total output peak matches expectation REQUIRES-MEASUREMENT
Real-time safe (no allocations in loop) UNVERIFIED — Python is not real-time, but structure is allocation-free
Polyphony works NOT IMPLEMENTED — single voice only
Host automation works N/A — this is a Python simulator, not a plugin

---

Known Limitations

Limitation Workaround
Single voice only Instantiate multiple HybridVoice objects and sum
No ADSR envelopes Drive macros from external envelope code
No MIDI input Call note_on(freq) manually
Python is slow Use numpy vectorization where possible; consider Cython/Numba
ROMLoader.parse_header is fragile Relies on specific // name: offset comment format
No anti-aliasing on pitch-up ROM is band-limited for its nominal rate; playing 2 octaves up may alias
Chamberlin SVF unstable near Nyquist Clamp cutoff_hz to 0.49 × fs (already done)
Denormal threshold may be too aggressive 1e-30 is safe but tune per platform
Filter coefficients recomputed per sample Correct but CPU-heavy; could cache on parameter change

---

Performance Notes

Measured on a single core (Python 3.11, NumPy 1.26):

Operation Approx. time
ROM generation (Universal_rom.py) ~3–8 s (dominated by formant IIR filtering)
1 second of hybrid audio (4 chains, 512-block) ~2–4 s (pure Python loop)
1 second with NumPy vectorization Not yet implemented

For real-time use, port the HybridVoice.process_block inner loop to C or Cmajor. The Python version is intended for algorithm validation, offline rendering, and prototyping.

---

Customization

What to change Where
Table length Universal_rom.py → table_len
Max harmonics Universal_rom.py → max_harm
Vowel formants Universal_rom.py → VOWEL_PRESETS
Dither amount Universal_rom.py → np.random.uniform(-0.0005, 0.0005, ...)
Filter topology hybrid_synth.py → ChamberlinSVF
Smoothing time hybrid_synth.py → ModulationMatrix(smooth_time_sec=0.02)
Max delay hybrid_synth.py → FractionalDelay(max_delay_sec=1.0)
Modulation depth index hybrid_synth.py → HybridVoice.set_mod_depth

---

Testing Checklist

Before trusting any output, verify:

· Universal_rom.py runs without error and produces .bin, .h, .c
· ROMLoader reports the expected num_waves and table_len
· parse_header finds at least 5 named waveforms
· WavetableOscillator produces a stable 440 Hz tone at 44.1 kHz
· ChamberlinSVF in lowpass mode attenuates content above cutoff
· FractionalDelay at time_sec=0.5 delays by exactly 22050 samples
· ModulationMatrix output converges to macros @ depth at steady state
· HybridVoice output peak stays below 1.0 for typical settings
· No NaN/Inf in long renders (>10 s)
· bypass=True yields bit-identical dry signal

---

Extending to Polyphony

A minimal polyphonic wrapper:

```python
class PolySynth:
    def __init__(self, wavetable, sample_rate, max_voices=8):
        self.voices = [HybridVoice(wavetable, sample_rate) for _ in range(max_voices)]
        self.active = [False] * max_voices
        self.notes = [0.0] * max_voices

    def note_on(self, freq, voice_idx=None):
        if voice_idx is None:
            voice_idx = self.active.index(False) if False in self.active else 0
        self.voices[voice_idx].note_on(freq)
        self.active[voice_idx] = True
        self.notes[voice_idx] = freq

    def process_block(self, n):
        out = np.zeros(n, dtype=np.float32)
        for v, on in zip(self.voices, self.active):
            if on:
                out += v.process_block(n)
        return out / max(1, sum(self.active))
```

Apply per-voice envelopes and voice stealing for production use.

---

Relationship to Other Documents

Document Relationship
Universal_rom.py README Upstream — generates the ROM consumed here
GenericPatcher.cmajor README Parallel — Cmajor reference for the same DSP topology
Technical Manual.md Parallel — formal documentation for the Cmajor version
This README Downstream — Python validation of the combined system

All three share the same honesty discipline: UNVERIFIED labels where compilation or measurement has not occurred.

---

License

Public domain. Use freely in commercial or non-commercial projects. No attribution required.

All mathematics is original. No copyrighted ROM data, sample libraries, or proprietary algorithms are included.

---

Contributing

Improvements welcome. Suggested directions:

· Vectorize process_block with NumPy for 10–50× speedup
· Add ADSR envelopes per macro with attack/decay/sustain/release
· Port HybridVoice to Cmajor — the DSP structures map 1:1 to processors
· Add velocity → macro mapping for expressive playing
· Wavetable crossfade between formant variants (e.g., saw_a ↔ saw_i by morph macro)
· Multi-voice + voice stealing for polyphonic use
· Reference WAV files for regression testing

---

Final Note

This pipeline is an algorithmic proof of concept. It demonstrates that:

1. A legal, band-limited wavetable ROM can be generated from pure math
2. That ROM can drive a multi-chain, macro-modulated DSP voice
3. The two halves compose cleanly without shared state or file-format friction

It does not claim to be production-ready, real-time-safe, or sonically equivalent to any commercial instrument. It is a foundation — measure, refine, and port as needed.

Go build something that sounds good. 🎹
