import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: You against the gate. Can you spot the fraud?";
export { contentType, size };
export default function ShareImage() {
  return shareImage("You against the gate.", "Can you spot the fraud?");
}
