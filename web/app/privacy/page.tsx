import type { Metadata } from "next";
import Link from "next/link";
import { Contact, LegalPage } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Privacy policy" };

export default function Privacy() {
  return (
    <LegalPage title="Privacy policy">
      <h2>In short</h2>
      <p>This version of the site has no accounts, analytics or advertising. The demo sends the example you pick and the changes you make to our model, which answers and does not store them. We do not ask for personal information, and we do not sell any.</p>
      <h2>What is processed</h2>
      <p>To show you a page, the company hosting the site receives technical details such as your IP address, browser type and the page requested. It uses them to deliver the site and keep it secure. The host and how long it keeps these records will be named here before launch.</p>
      <h2>Research data</h2>
      <p>The research uses public datasets that their authors describe as anonymised or artificial. We do not try to identify anyone in them. Examples shown on this site are made up.</p>
      <h2>Cookies</h2>
      <p>This version sets none. See the <Link href="/cookies">cookie policy</Link>.</p>
      <h2>Your rights</h2>
      <p>Depending on where you live, you may have the right to see, correct or delete information about you, to object to its use, and to complain to your data protection authority. Contact us to use these rights.</p>
      <h2>If this changes</h2>
      <p>Later versions may add sign-in for reviewers. This page will be updated before that feature starts, and will say what is stored, why and for how long.</p>
      <h2>Contact</h2>
      <Contact />
    </LegalPage>
  );
}
