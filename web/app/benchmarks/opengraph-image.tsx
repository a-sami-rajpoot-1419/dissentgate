import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: How we compare. Losses included.";
export { contentType, size };
export default function ShareImage() {
  return shareImage("How we compare.", "Losses included.");
}
