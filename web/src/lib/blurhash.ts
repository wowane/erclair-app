// BlurHash decoder (https://blurha.sh), paired with worker/src/erclair_worker/blurhash.py.
// Renders a tiny image as a data URL, painted while the real thumbnail loads.

const CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#$%*+,-.:;=?@[]^_{|}~";

function base83(str: string): number {
  let value = 0;
  for (const c of str) value = value * 83 + CHARS.indexOf(c);
  return value;
}

const toLinear = (v: number) => {
  const c = v / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};

const toSrgb = (v: number) => {
  const c = Math.max(0, Math.min(1, v));
  return Math.trunc(c <= 0.0031308 ? c * 12.92 * 255 + 0.5 : (1.055 * c ** (1 / 2.4) - 0.055) * 255 + 0.5);
};

const signPow = (v: number, exp: number) => Math.sign(v) * Math.abs(v) ** exp;

/** RGBA pixels of a `width`×`height` image, or null if the hash is malformed. */
export function decode(hash: string, width: number, height: number): Uint8ClampedArray<ArrayBuffer> | null {
  if (hash.length < 6) return null;
  const size = base83(hash[0]!);
  const nx = (size % 9) + 1;
  const ny = Math.floor(size / 9) + 1;
  if (hash.length !== 4 + 2 * nx * ny) return null;
  const maxAc = (base83(hash[1]!) + 1) / 166;

  const colors: [number, number, number][] = [];
  for (let i = 0; i < nx * ny; i++) {
    if (i === 0) {
      const dc = base83(hash.slice(2, 6));
      colors.push([toLinear(dc >> 16), toLinear((dc >> 8) & 255), toLinear(dc & 255)]);
    } else {
      const ac = base83(hash.slice(4 + i * 2, 6 + i * 2));
      const q = [Math.floor(ac / 361), Math.floor(ac / 19) % 19, ac % 19];
      colors.push(q.map((v) => signPow((v - 9) / 9, 2) * maxAc) as [number, number, number]);
    }
  }

  const pixels = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let r = 0,
        g = 0,
        b = 0;
      for (let j = 0; j < ny; j++) {
        for (let i = 0; i < nx; i++) {
          const basis = Math.cos((Math.PI * x * i) / width) * Math.cos((Math.PI * y * j) / height);
          const c = colors[i + j * nx]!;
          r += c[0] * basis;
          g += c[1] * basis;
          b += c[2] * basis;
        }
      }
      const o = 4 * (x + y * width);
      pixels[o] = toSrgb(r);
      pixels[o + 1] = toSrgb(g);
      pixels[o + 2] = toSrgb(b);
      pixels[o + 3] = 255;
    }
  }
  return pixels;
}

const cache = new Map<string, string>();

/** A 32 px PNG data URL for CSS backgrounds (memoised; browser only). */
export function blurhashUrl(hash: string | null): string | null {
  if (!hash || typeof document === "undefined") return null;
  const hit = cache.get(hash);
  if (hit) return hit;
  const pixels = decode(hash, 32, 32);
  if (!pixels) return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 32;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.putImageData(new ImageData(pixels, 32, 32), 0, 0);
  const url = canvas.toDataURL();
  cache.set(hash, url);
  return url;
}
