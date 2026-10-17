// Synthetic registration body; intentionally not PAN-shaped (TDS and other registrations are allowed).
export function syntheticGstin(state = "07"): string {
  const chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  const body = state + "000000000000";
  let sum = 0;
  for (let i = 0; i < body.length; i++) {
    const product = chars.indexOf(body[i]!) * (i % 2 ? 2 : 1);
    sum += Math.floor(product / 36) + product % 36;
  }
  return body + chars[(36 - sum % 36) % 36];
}
