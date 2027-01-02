/** A first guess for the login of someone who signs up with their address: the part before the @, in the characters the API accepts. */
export function suggestLogin(email: string): string {
  const local = email.split("@")[0].toLowerCase();
  return local
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9._-]+/g, ".")
    .replace(/^[^a-z0-9]+/, "")
    .slice(0, 32);
}
