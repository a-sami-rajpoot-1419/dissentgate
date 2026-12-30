import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: Every card has a past. The gate remembers it.";
export { contentType, size };
export default function ShareImage() {
  return shareImage("Every card has a past.", "The gate remembers it.");
}
