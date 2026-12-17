#!/usr/bin/env python3
"""
Universal ROM Generator with Formant/Vowel Waves
Pure math – no copyrighted data. Produces:
  - universal_rom.bin  (float32 binary with header)
  - universal_rom.h    (C header with offsets)
  - universal_rom.c    (C source with the data array)
Optionally writes preview WAVs if soundfile is installed.
"""

import numpy as np
from scipy.signal import windows, iirpeak, lfilter
import os

# ---------- Band-Limited Waveform Functions ----------
def bandlimited_saw(x, max_harm=64, beta=8.0):
    """Kaiser-windowed band-limited sawtooth."""
    k = np.arange(1, max_harm + 1)
    win = windows.kaiser(max_harm + 1, beta)[1:]  # exclude first coeff
    coeffs = (2 / (np.pi * k)) * (-1)**(k + 1) * win
    return np.sum(coeffs[:, None] * np.sin(2 * np.pi * k[:, None] * x), axis=0)

def bandlimited_pulse(x, duty=0.5, max_harm=64, beta=8.0):
    """Band-limited pulse with variable duty cycle."""
    k = np.arange(1, max_harm + 1)
    win = windows.kaiser(max_harm + 1, beta)[1:]
    coeffs = (4 / (np.pi * k)) * np.sin(np.pi * k * duty) * win
    return np.sum(coeffs[:, None] * np.cos(2 * np.pi * k[:, None] * x), axis=0)

def bandlimited_triangle(x, max_harm=64, beta=8.0):
    """Band-limited triangle (odd harmonics only)."""
    k = np.arange(1, max_harm + 1, 2)
    win = windows.kaiser(len(k) + 1, beta)[1:]
    coeffs = (8 / (np.pi**2 * k**2)) * (-1)**((k - 1)//2) * win
    return np.sum(coeffs[:, None] * np.sin(2 * np.pi * k[:, None] * x), axis=0)

# ---------- Single Waveform Generator ----------
def generate_waveform(table_len=2048, max_harm=64, params=None):
    """
    Generate one cycle from parameter dict.
    Keys: alpha, beta, gamma, delta, epsilon, duty, k_sat, phase_distort
    """
    if params is None:
        params = {'alpha': 1.0, 'beta': 0, 'gamma': 0, 'delta': 0, 'epsilon': 0,
                  'duty': 0.5, 'k_sat': 0.0, 'phase_distort': 0.0}
    
    x = np.linspace(0, 1, table_len, endpoint=False)
    
    # Phase Distortion (applied to all components)
    pd = params.get('phase_distort', 0.0)
    if pd != 0.0:
        x_warp = np.mod(x + pd * np.sin(2 * np.pi * x), 1.0)
    else:
        x_warp = x

    # Components
    sine = np.sin(2 * np.pi * x_warp)
    saw = bandlimited_saw(x_warp, max_harm)
    pulse = bandlimited_pulse(x_warp, params.get('duty', 0.5), max_harm)
    tri = bandlimited_triangle(x_warp, max_harm)
    rounded_sq = (2 / np.pi) * np.arcsin(np.sin(2 * np.pi * x_warp))

    # Blend
    weights = np.array([params['alpha'], params['beta'], params['gamma'],
                        params['delta'], params['epsilon']])
    weights = np.maximum(weights, 0)          # no negative
    weights /= (np.sum(weights) + 1e-12)
    
    y = (weights[0] * sine +
         weights[1] * rounded_sq +
         weights[2] * saw +
         weights[3] * pulse +
         weights[4] * tri)

    # Soft Saturation
    k = params.get('k_sat', 0.0)
    if k > 0:
        y = y / (1 + k * np.abs(y))
    
    # Dither (subtle)
    y += np.random.uniform(-0.0005, 0.0005, table_len)

    # Normalise
    peak = np.max(np.abs(y))
    if peak > 0:
        y = y / peak
    return y.astype(np.float32)

# ---------- Formant Filter ----------
VOWEL_PRESETS = {
    'a': [(730, 100), (1090, 120), (2440, 150)],   # "father"
    'e': [(530, 90),  (1840, 130), (2480, 160)],   # "bet"
    'i': [(270, 80),  (2290, 150), (3010, 200)],   # "beet"
    'o': [(460, 100), (1020, 120), (2520, 160)],   # "boat"
    'u': [(300, 80),  (870, 120),  (2240, 180)],   # "boot"
}

def apply_formant_filter(wave, formants, fs=44100):
    """
    Parallel formant filtering using IIR peak filters.
    formants: list of (center_freq_hz, bandwidth_hz)
    """
    out = np.zeros_like(wave, dtype=np.float64)
    for f, bw in formants:
        b, a = iirpeak(f, Q=f/bw, fs=fs)
        out += lfilter(b, a, wave.astype(np.float64))
    # Normalise to [-1, 1]
    peak = np.max(np.abs(out))
    if peak > 0:
        out = out / peak
    return out.astype(np.float32)

# ---------- Universal ROM Builder ----------
def build_universal_rom(table_len=2048, max_harm=64,
                        output_bin="universal_rom.bin",
                        output_header="universal_rom.h"):
    """
    Builds a ROM with base waveforms and formant-filtered variants.
    Returns dict of waveform name -> offset in samples.
    """
    # ---------- Define base waveforms (pure shapes + blends) ----------
    base_presets = {
        'sine':       {'alpha': 1.0},
        'saw':        {'gamma': 1.0},
        'square':     {'delta': 1.0, 'duty': 0.5},
        'triangle':   {'epsilon': 1.0},
        'rounded_sq': {'beta': 1.0},
        'saw_square': {'gamma': 0.5, 'delta': 0.5, 'duty': 0.5},
        'sine_saw':   {'alpha': 0.3, 'gamma': 0.7},
        'saw_warm':   {'gamma': 1.0, 'k_sat': 0.2},
        'square_warm':{'delta': 1.0, 'duty': 0.5, 'k_sat': 0.15},
        'pd_sine':    {'alpha': 1.0, 'phase_distort': 0.2},
        'pd_saw':     {'gamma': 1.0, 'phase_distort': 0.15},
        'pd_square':  {'delta': 1.0, 'duty': 0.5, 'phase_distort': 0.1},
    }
    # Add many pulse widths
    for d in np.arange(0.05, 0.95, 0.05):
        base_presets[f'pulse_{int(d*100):02d}'] = {'delta': 1.0, 'duty': d}
    
    # ---------- Decide which bases get vowel variants ----------
    vowel_bases = ['saw', 'square', 'triangle', 'pulse_25']  # pick your favourites
    # Ensure these bases exist
    for b in vowel_bases:
        if b not in base_presets:
            # if missing, add a default (e.g., pulse_25 is already there from loop)
            pass
    
    # ---------- Build the ROM ----------
    rom = []
    offsets = {}
    current_offset = 0

    # First pass: generate all base waves and store them
    for name, params in base_presets.items():
        wave = generate_waveform(table_len, max_harm, params)
        rom.append(wave)
        offsets[name] = current_offset
        current_offset += table_len

    # Second pass: for each vowel base, generate vowel-filtered variants
    for base_name in vowel_bases:
        if base_name not in base_presets:
            continue
        # Generate the base wave (we could recompute or store it, but we recompute for simplicity)
        params = base_presets[base_name]
        base_wave = generate_waveform(table_len, max_harm, params)
        for vowel_name, formants in VOWEL_PRESETS.items():
            vowel_wave = apply_formant_filter(base_wave, formants)
            rom.append(vowel_wave)
            offsets[f"{base_name}_{vowel_name}"] = current_offset
            current_offset += table_len

    # Concatenate all waves
    rom_array = np.concatenate(rom)

    # ---------- Write Binary ROM ----------
    # Header: [num_waves (uint32), table_len (uint32)]
    header = np.array([len(offsets), table_len], dtype=np.uint32)
    with open(output_bin, 'wb') as f:
        header.tofile(f)
        rom_array.astype(np.float32).tofile(f)

    # ---------- Write C Header ----------
    with open(output_header, 'w') as f:
        f.write("// Universal ROM with formant waves - Pure math, legal\n")
        f.write(f"#define ROM_NUM_WAVES {len(offsets)}\n")
        f.write(f"#define ROM_TABLE_LEN {table_len}\n")
        f.write("extern const float rom_data[];\n")
        f.write("// Waveform offsets (in samples):\n")
        for name, off in offsets.items():
            f.write(f"// {name}: {off}\n")

    # ---------- Write C Source ----------
    c_source = output_header.replace('.h', '.c')
    with open(c_source, 'w') as f:
        f.write('#include "universal_rom.h"\n\n')
        f.write('const float rom_data[] = {\n')
        for i, val in enumerate(rom_array):
            f.write(f'{val:.8f}f, ')
            if (i + 1) % 8 == 0:
                f.write('\n')
        f.write('};\n')

    print(f"✅ Universal ROM built: {len(offsets)} waveforms × {table_len} samples.")
    print(f"   Binary: {output_bin} ({os.path.getsize(output_bin)} bytes)")
    print(f"   C header: {output_header}")
    print(f"   C source: {c_source}")
    return offsets

# ---------- Main ----------
if __name__ == "__main__":
    # Generate the ROM
    offsets = build_universal_rom(table_len=2048, max_harm=64)

    # Optional: Write a few preview WAVs (requires soundfile)
    try:
        import soundfile as sf
        # list a few interesting waves
        preview_waves = ['saw', 'square', 'saw_a', 'saw_i', 'square_u']
        for name in preview_waves:
            if name in offsets:
                idx = offsets[name]
                # read from the binary (we know the header is 8 bytes, then float data)
                with open('universal_rom.bin', 'rb') as f:
                    f.seek(8 + idx * 4 * 2048)  # 4 bytes per float
                    wave = np.fromfile(f, dtype=np.float32, count=2048)
                sf.write(f'{name}.wav', wave, 44100)
        print("   Preview WAVs written: " + ', '.join(preview_waves))
    except ImportError:
        print("   (soundfile not installed – skip WAV previews)")

    print("\nDone! You can now drop the generated files into your project.")
