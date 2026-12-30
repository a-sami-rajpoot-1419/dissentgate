import { contentType, shareImage, size } from "@/lib/shareImage";

export const alt = "DissentGate: The documents. Report, results and guides.";
export { contentType, size };
export default function ShareImage() {
  return shareImage("The documents.", "Report, results and guides.");
}
