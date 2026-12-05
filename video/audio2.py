import numpy as np, wave

SR = 44100
DUR = 110.5
N = int(SR * DUR)
rng = np.random.default_rng(8)
out = np.zeros(N, np.float32)
tt = np.arange(N) / SR

# drone: D2 + A2 with slow swell
drone = (np.sin(2 * np.pi * 73.42 * tt) + .6 * np.sin(2 * np.pi * 110.0 * tt) + .25 * np.sin(2 * np.pi * 146.83 * tt))
drone *= .5 + .5 * np.sin(2 * np.pi * tt / 11) ** 2
env = np.clip(tt / 4, 0, 1) * np.clip((DUR - tt) / 3, 0, 1)
out += .05 * drone * env

DARK = [(46, 58), (86, 100)]
def is_dark(t): return any(a <= t < b for a, b in DARK)

def pluck(t0, f, amp):
    L = int(SR * 3.2); i0 = int(t0 * SR)
    if i0 >= N: return
    L = min(L, N - i0); t = np.arange(L) / SR
    bend = 1 + .006 * np.exp(-t * 18)
    s = np.zeros(L, np.float32)
    for k in range(1, 7):
        s += (1 / k ** 1.25) * np.exp(-t * (1.6 + k * 1.3)) * np.sin(2 * np.pi * f * k * bend * t)
    s *= np.clip(t / .004, 0, 1)
    out[i0:i0 + L] += amp * s

PENTA = [293.66, 349.23, 392.0, 440.0, 523.25, 587.33]
t = 1.2
while t < DUR - 3:
    dk = is_dark(t)
    f = PENTA[rng.integers(0, len(PENTA))] * (.5 if dk else 1)
    pluck(t, f, .16 if dk else .12)
    if not dk and rng.random() < .3: pluck(t + .18, f * 1.5 if f < 450 else f / 1.5, .07)
    t += rng.uniform(1.6, 2.6) if dk else rng.uniform(.9, 1.6)

def boom(t0, amp=.55, f0=90):
    L = int(SR * 1.4); i0 = int(t0 * SR); L = min(L, N - i0); t = np.arange(L) / SR
    f = f0 * np.exp(-t * 1.2) + 38
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 3.2)
    nz = rng.normal(0, 1, L).astype(np.float32)
    nz = np.convolve(nz, np.ones(40) / 40, 'same') * np.exp(-t * 14) * 1.5
    out[i0:i0 + L] += amp * (s + nz)

boom(1.6, .45)
boom(11.3, .3); boom(16.1, .3); boom(23.4, .35)
boom(53.2, .7, 70)
for tt in (76.3, 76.8, 77.3, 77.8): boom(tt, .3, 110)
boom(93.0, .7, 60); boom(95.6, .4, 80)
boom(106.4, .35)

# soft reverb-ish echo
d = int(SR * .23)
wet = out.copy()
for k in range(1, 5): wet[d * k:] += out[:-d * k] * (.35 ** k)
out = wet
out /= np.abs(out).max() / .82
st = np.stack([out, np.roll(out, int(SR * .012))], 1)
pcm = (st * 32767).astype(np.int16)
(__import__('pathlib').Path(__file__).resolve().parent / 'out' / 'v2').mkdir(parents=True, exist_ok=True)
with wave.open(str(__import__('pathlib').Path(__file__).resolve().parent / 'out' / 'v2' / 'music.wav'), 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
