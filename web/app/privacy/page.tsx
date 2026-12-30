import type { Metadata } from "next";
import Link from "next/link";
import { DataTable } from "@/components/DataTable";
import { Contact, LegalPage } from "@/components/LegalPage";
import { operator, repository } from "@/lib/site";

export const metadata: Metadata = {
  title: "Privacy policy",
  description: "What the DissentGate website processes, who sees it and for how long.",
};

export default function Privacy() {
  return (
    <LegalPage title="Privacy policy">
      <h2>In short</h2>
      <p>
        The site has no accounts, cookies, analytics or advertising. It does not ask for personal information, and we
        sell nothing. The companies that host it see your IP address, because no website can be delivered without it.
      </p>
      <h2>Who is responsible</h2>
      <Contact />
      <h2>What is processed</h2>
      <DataTable
        caption="Information, reason and time"
        head={["What", "Why", "How long"]}
        rows={[
          [
            "IP address, browser type, page and time of a visit",
            "Vercel hosts the website and needs these to deliver it and keep it secure",
            "The logs we can open are kept for up to 1 hour. Vercel keeps its own records as its notice says",
          ],
          [
            "The example card and the changes you make in the demo",
            "Our model service, hosted by Railway, judges the payment",
            "Not stored by us. The answer goes back to your browser",
          ],
          [
            "Technical logs of the model service: time, address asked for, result and a random reference",
            "To find faults. They do not hold your IP address or your changes",
            "Up to 7 days",
          ],
          [
            "Your email address and message, if you write to us",
            "To answer you",
            "Until the matter is closed. You can ask us to delete it sooner",
          ],
        ]}
      />
      <p>
        We rely on our legitimate interest in running a working and safe site, and in answering people who write to us.
      </p>
      <h2>Who else is involved</h2>
      <ul>
        <li>
          <strong>Vercel</strong> hosts the website. See its{" "}
          <a href="https://vercel.com/legal/privacy-notice">privacy notice</a>.
        </li>
        <li>
          <strong>Railway</strong> hosts the model service. Your browser never contacts it directly. See its{" "}
          <a href="https://railway.com/legal/privacy">privacy policy</a>.
        </li>
        <li>
          <strong>Google</strong> handles our email, if you write to us.
        </li>
        <li>
          <strong>GitHub</strong> shows our code and problem reports. What you post there is public.
        </li>
      </ul>
      <p>These companies may process information in countries other than yours, such as the United States.</p>
      <h2>Research data</h2>
      <p>
        The research uses public datasets that their authors describe as anonymised or artificial. We do not try to
        identify anyone in them. The cards in the demo are simulated.
      </p>
      <h2>Your rights</h2>
      <p>
        Depending on where you live, you may have the right to see, correct or delete information about you, to object
        to its use, and to complain to your data protection authority. Email {operator.contact} to use these rights. We
        usually cannot tell which visit was yours, so there may be nothing to find.
      </p>
      <h2>Children</h2>
      <p>The site is not aimed at children, and we do not knowingly collect information about them.</p>
      <h2>Cookies</h2>
      <p>
        None. See the <Link href="/cookies">cookie policy</Link>.
      </p>
      <h2>If this changes</h2>
      <p>
        This page changes before anything new is collected. Earlier versions stay visible in the{" "}
        <a href={repository}>public code history</a>.
      </p>
    </LegalPage>
  );
}
