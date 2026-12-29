import type { Metadata } from "next";
import { Demo } from "./Demo";

export const metadata: Metadata = {
  title: "Demo",
  description: "Step through simulated cards and see the model approve, block or ask a person.",
};

export default function DemoPage() {
  return <Demo />;
}
