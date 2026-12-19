import { api, AuthUser, setStoredToken } from "@/lib/api";

function b64urlToBuffer(b64url: string): ArrayBuffer {
  const padded = b64url.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (b64url.length % 4)) % 4);
  const bin = atob(padded);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes.buffer;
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
      authenticatorSelection: opts.authenticatorSelection as AuthenticatorSelectionCriteria,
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
