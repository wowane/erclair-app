/** WebAuthn in the browser: passkeys, security keys (YubiKey…), Bitwarden. The API speaks JSON with binary values in
 *  base64url; the browser wants ArrayBuffers. Both directions are converted here and nowhere else. */

export function bytesToB64u(buffer: ArrayBuffer | Uint8Array): string {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export function b64uToBytes(text: string): Uint8Array<ArrayBuffer> {
  const padded = text.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4 - (text.length % 4)) % 4);
  return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
}

type Descriptor = { type: "public-key"; id: string; transports?: string[] };

export type CreationOptionsJson = {
  rp: { id: string; name: string };
  user: { id: string; name: string; displayName: string };
  challenge: string;
  pubKeyCredParams: { type: "public-key"; alg: number }[];
  timeout: number;
  attestation: AttestationConveyancePreference;
  authenticatorSelection: AuthenticatorSelectionCriteria;
  excludeCredentials: Descriptor[];
};

export type RequestOptionsJson = {
  rpId: string;
  challenge: string;
  timeout: number;
  userVerification: UserVerificationRequirement;
  allowCredentials: Descriptor[];
};

const descriptors = (list: Descriptor[]): PublicKeyCredentialDescriptor[] =>
  list.map((d) => ({
    type: d.type,
    id: b64uToBytes(d.id),
    transports: d.transports as AuthenticatorTransport[] | undefined,
  }));

export function creationOptions(json: CreationOptionsJson): PublicKeyCredentialCreationOptions {
  return {
    ...json,
    challenge: b64uToBytes(json.challenge),
    user: { ...json.user, id: b64uToBytes(json.user.id) },
    excludeCredentials: descriptors(json.excludeCredentials),
  };
}

export function requestOptions(json: RequestOptionsJson): PublicKeyCredentialRequestOptions {
  return { ...json, challenge: b64uToBytes(json.challenge), allowCredentials: descriptors(json.allowCredentials) };
}

/** What `navigator.credentials.create()` gave back, as the API reads it. */
export type RegisteredCredential = {
  id: string;
  transports: string[];
  response: { clientDataJSON: string; attestationObject: string };
};

/** What `navigator.credentials.get()` gave back, as the API reads it. */
export type AssertedCredential = {
  id: string;
  response: { clientDataJSON: string; authenticatorData: string; signature: string };
};

/** The person closed the browser's prompt, or the browser refused (no matching key, not allowed here). */
export class PasskeyCancelled extends Error {}

export function passkeysSupported(): boolean {
  return typeof window !== "undefined" && "PublicKeyCredential" in window && Boolean(navigator.credentials);
}

async function ceremony<T>(run: () => Promise<Credential | null>): Promise<T> {
  let credential: Credential | null;
  try {
    credential = await run();
  } catch (err) {
    if (err instanceof DOMException && ["NotAllowedError", "AbortError", "InvalidStateError"].includes(err.name))
      throw new PasskeyCancelled(err.name);
    throw err;
  }
  if (!credential) throw new PasskeyCancelled("none");
  return credential as T;
}

export async function createPasskey(json: CreationOptionsJson): Promise<RegisteredCredential> {
  const credential = await ceremony<PublicKeyCredential>(() =>
    navigator.credentials.create({ publicKey: creationOptions(json) }),
  );
  const response = credential.response as AuthenticatorAttestationResponse;
  return {
    id: bytesToB64u(credential.rawId),
    transports: response.getTransports?.() ?? [],
    response: {
      clientDataJSON: bytesToB64u(response.clientDataJSON),
      attestationObject: bytesToB64u(response.attestationObject),
    },
  };
}

export async function getPasskey(json: RequestOptionsJson): Promise<AssertedCredential> {
  const credential = await ceremony<PublicKeyCredential>(() =>
    navigator.credentials.get({ publicKey: requestOptions(json) }),
  );
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    id: bytesToB64u(credential.rawId),
    response: {
      clientDataJSON: bytesToB64u(response.clientDataJSON),
      authenticatorData: bytesToB64u(response.authenticatorData),
      signature: bytesToB64u(response.signature),
    },
  };
}
