import { describe, expect, it } from "vitest";

import { b64uToBytes, bytesToB64u, creationOptions, requestOptions } from "./webauthn";

describe("base64url", () => {
  it("round-trips every byte value without padding or unsafe characters", () => {
    const all = Uint8Array.from({ length: 256 }, (_, i) => i);
    const text = bytesToB64u(all);
    expect(text).not.toMatch(/[+/=]/);
    expect([...b64uToBytes(text)]).toEqual([...all]);
  });

  it("matches the API's encoding (RFC 4648 §5)", () => {
    expect(bytesToB64u(Uint8Array.from([0xfb, 0xff, 0xfe]))).toBe("-__-");
    expect([...b64uToBytes("-__-")]).toEqual([0xfb, 0xff, 0xfe]);
    expect(bytesToB64u(new Uint8Array())).toBe("");
  });

  it("accepts an ArrayBuffer as the browser gives it", () => {
    expect(bytesToB64u(Uint8Array.from([1, 2, 3]).buffer)).toBe("AQID");
  });
});

describe("options from the API", () => {
  const id = bytesToB64u(Uint8Array.from([7, 7, 7]));

  it("turns the registration options into what the browser takes", () => {
    const o = creationOptions({
      rp: { id: "photos.example.test", name: "erclair" },
      user: { id, name: "lea", displayName: "Léa" },
      challenge: id,
      pubKeyCredParams: [{ type: "public-key", alg: -7 }],
      timeout: 1000,
      attestation: "none",
      authenticatorSelection: { residentKey: "preferred" },
      excludeCredentials: [{ type: "public-key", id }],
    });
    expect([...new Uint8Array(o.challenge as ArrayBuffer)]).toEqual([7, 7, 7]);
    expect([...new Uint8Array(o.user.id as ArrayBuffer)]).toEqual([7, 7, 7]);
    expect([...new Uint8Array(o.excludeCredentials?.[0]?.id as ArrayBuffer)]).toEqual([7, 7, 7]);
    expect(o.rp.id).toBe("photos.example.test");
  });

  it("turns the sign-in options into what the browser takes, keeping the transports", () => {
    const o = requestOptions({
      rpId: "photos.example.test",
      challenge: id,
      timeout: 1000,
      userVerification: "preferred",
      allowCredentials: [{ type: "public-key", id, transports: ["usb"] }],
    });
    expect(o.allowCredentials?.[0]?.transports).toEqual(["usb"]);
    expect([...new Uint8Array(o.allowCredentials?.[0]?.id as ArrayBuffer)]).toEqual([7, 7, 7]);
  });
});
