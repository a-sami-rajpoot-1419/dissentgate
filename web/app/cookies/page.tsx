import type { Metadata } from "next";
import { LegalPage } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Cookie policy" };

export default function Cookies() {
  return (
    <LegalPage title="Cookie policy">
      <h2>Cookies we use</h2>
      <p>None. This version of the site stores nothing on your device, which is why there is no cookie banner.</p>
      <h2>If we add some</h2>
      <ul>
        <li><strong>Needed for sign-in and security:</strong> these would be listed here with their name, purpose and lifetime.</li>
        <li><strong>Optional, such as analytics:</strong> these would stay off until you agree. Refusing would be as easy as accepting, and you could change your mind at any time.</li>
      </ul>
      <h2>Your browser</h2>
      <p>You can view, block or delete cookies from any site in your browser&rsquo;s settings.</p>
    </LegalPage>
  );
}
