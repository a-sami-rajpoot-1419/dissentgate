import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: Everything we tried. Failures left in.";
export { contentType, size };
export default function ShareImage() {
  return shareImage("Everything we tried.", "Failures left in.");
}
