import { api, AuthUser, setStoredToken } from "@/lib/api";

const B64_LOOKUP = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function b64urlToBuffer(b64url: string): ArrayBuffer {
  const cleaned = (b64url || "")
    .trim()
    .replace(/\s+/g, "")
    .replace(/-/g, "+")
    .replace(/_/g, "/")
    .replace(/=+$/, "");

  const bytes: number[] = [];
  let buffer = 0;
  let bits = 0;
  for (let i = 0; i < cleaned.length; i++) {
    const val = B64_LOOKUP.indexOf(cleaned[i]);
    if (val === -1) continue;
    buffer = (buffer << 6) | val;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buffer >> bits) & 0xff);
    }
  }
  return new Uint8Array(bytes).buffer;
}

function bufferToB64url(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function isWebAuthnSupported(): boolean {
  return typeof window !== "undefined" && !!window.PublicKeyCredential && !!navigator.credentials;
}

export async function registerFingerprint(): Promise<void> {
  if (!isWebAuthnSupported()) {
    throw new Error("Biometric passkeys are not supported in this browser.");
  }

  const opts = await api.webauthnRegisterOptions();
  const rpId = window.location.hostname;

  const credential = (await navigator.credentials.create({
    publicKey: {
      challenge: b64urlToBuffer(opts.challenge),
      rp: { name: opts.rp.name, id: rpId },
      user: {
        id: b64urlToBuffer(opts.user.id),
        name: opts.user.name,
        displayName: opts.user.displayName,
      },
      pubKeyCredParams: opts.pubKeyCredParams as PublicKeyCredentialParameters[],
      authenticatorSelection: {
        authenticatorAttachment: "platform",
        residentKey: "required",
        requireResidentKey: true,
        userVerification: "required",
      },
      timeout: opts.timeout,
    },
  })) as PublicKeyCredential | null;

  if (!credential) {
    throw new Error("Fingerprint registration was cancelled.");
  }

  const response = credential.response as AuthenticatorAttestationResponse;
  await api.webauthnRegisterVerify({
    id: credential.id,
    rawId: bufferToB64url(credential.rawId),
    clientDataJSON: bufferToB64url(response.clientDataJSON),
    attestationObject: bufferToB64url(response.attestationObject),
    deviceName: navigator.platform || "Biometric Passkey",
  });
}

export async function loginWithFingerprint(email?: string): Promise<{ access_token: string; user: AuthUser }> {
  if (!isWebAuthnSupported()) {
    throw new Error("Biometric passkeys are not supported in this browser.");
  }

  const opts = await api.webauthnLoginOptions(email);
  const rpId = window.location.hostname;

  const assertion = (await navigator.credentials.get({
    publicKey: {
      challenge: b64urlToBuffer(opts.challenge),
      rpId,
      allowCredentials: opts.allowCredentials.map((c) => ({
        type: "public-key",
        id: b64urlToBuffer(c.id),
      })),
      userVerification: "required",
      timeout: opts.timeout,
    },
  })) as PublicKeyCredential | null;

  if (!assertion) {
    throw new Error("Fingerprint verification was cancelled.");
  }

  const response = assertion.response as AuthenticatorAssertionResponse;
  const res = await api.webauthnLoginVerify({
    id: assertion.id,
    rawId: bufferToB64url(assertion.rawId),
    clientDataJSON: bufferToB64url(response.clientDataJSON),
    authenticatorData: bufferToB64url(response.authenticatorData),
    signature: bufferToB64url(response.signature),
  });
  setStoredToken(res.access_token);
  return res;
}
