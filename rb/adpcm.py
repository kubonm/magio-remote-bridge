"""IMA ADPCM decoder for the ATV voice stream (4-bit, mono)."""
import struct, wave

STEP = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66,
        73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408,
        449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066,
        2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630,
        9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
IDX = [-1, -1, -1, -1, 2, 4, 6, 8]


class Decoder:
    def __init__(self, pred=0, index=0, high_first=True):
        self.pred, self.index, self.high_first = pred, index, high_first

    def nibble(self, n):
        step = STEP[self.index]
        diff = step >> 3
        if n & 1: diff += step >> 2
        if n & 2: diff += step >> 1
        if n & 4: diff += step
        self.pred += -diff if n & 8 else diff
        self.pred = max(-32768, min(32767, self.pred))
        self.index = max(0, min(88, self.index + IDX[n & 7]))
        return self.pred

    def decode(self, data):
        out = []
        for b in data:
            a, c = (b >> 4, b & 15) if self.high_first else (b & 15, b >> 4)
            out.append(self.nibble(a)); out.append(self.nibble(c))
        return out


def to_wav(samples, path, rate=16000):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))


if __name__ == "__main__":
    import sys
    raw = open(sys.argv[1], "rb").read()
    for hf in (True, False):
        s = Decoder(high_first=hf).decode(raw)
        rough = sum((s[i] - s[i - 1]) ** 2 for i in range(1, len(s))) / max(1, sum(x * x for x in s))
        print(f"high_first={hf}: samples={len(s)} peak={max(map(abs, s))} roughness={rough:.3f}")
        to_wav(s, sys.argv[1].replace(".bin", f"_{'hi' if hf else 'lo'}.wav"))
