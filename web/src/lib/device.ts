export type PhoneOs = "ios" | "android";

/** The phone's system, read from the user agent; null on a computer or when unsure (the help then offers both).
 *  iPadOS 13+ announces itself as a Mac: a Mac with a touch screen is an iPad. */
export function phoneOs(userAgent: string, touchPoints = 0): PhoneOs | null {
  if (/iPhone|iPad|iPod/i.test(userAgent)) return "ios";
  if (/Android/i.test(userAgent)) return "android";
  if (/Macintosh/i.test(userAgent) && touchPoints > 1) return "ios";
  return null;
}
