import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: Voting or memory? Four questions, answered.";
export { contentType, size };
export default function ShareImage() {
  return shareImage("Voting or memory?", "Four questions, answered.");
}
