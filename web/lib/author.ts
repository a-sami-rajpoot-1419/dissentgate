/** Taken from the author's public portfolio on 29 December 2026. */
const portfolio = "https://abdulsamibinanwar.vercel.app";

export const author = {
  name: "Abdul Sami Bin Anwar",
  role: "Full-stack software engineer: AI, blockchain and secure systems",
  place: "Islamabad, Pakistan",
  portfolio,
  email: "abdulsamibinanwar2205@gmail.com",
} as const;

export const accounts = [
  { name: "Portfolio", text: "abdulsamibinanwar.vercel.app", href: portfolio },
  { name: "Email", text: author.email, href: `mailto:${author.email}` },
  { name: "GitHub", text: "a-sami-rajpoot-1419", href: "https://github.com/a-sami-rajpoot-1419" },
  { name: "LinkedIn", text: "abdul-sami-x1419", href: "https://www.linkedin.com/in/abdul-sami-x1419" },
  { name: "X", text: "@AbdulSamiRajpo3", href: "https://x.com/AbdulSamiRajpo3" },
  { name: "Credly", text: "Certificates and badges", href: "https://www.credly.com/users/abdul-sami-bin-anwar" },
] as const;

export const skills = [
  ["Full-stack products", "From requirements to production: architecture, databases, interfaces and deployment."],
  [
    "AI integrations",
    "MCP servers, knowledge graphs and search that give AI assistants the right context and permissions.",
  ],
  ["Blockchain", "Smart contracts for escrow and settlement, relayers and bridges between EVM and Cosmos chains."],
  ["Security", "Access control, data loss prevention and encryption in the browser."],
  ["Payments and billing", "Stripe subscriptions, credits, payouts and webhooks that charge exactly once."],
  ["Applied research", "Open questions turned into tested answers, with the limits and failures written down."],
] as const;

export const projects = [
  [
    "HeyBrain",
    "Shared AI memory for teams, at Funavry Technologies. My part: the MCP server, data connectors, data loss prevention and billing.",
    `${portfolio}/projects/heybrain`,
  ],
  [
    "AIVM Blockchain",
    "A chain for verifiable AI, in development at Funavry Technologies. My part: escrow contracts, relayers, bridges and oracle links.",
    `${portfolio}/projects/aivm-blockchain`,
  ],
  [
    "DatumSynq",
    "Verified identity and rights, at Funavry Technologies. My part: deal workflows, provenance contracts, billing and payouts.",
    `${portfolio}/projects/datumsynq`,
  ],
  ["Tessera", "Messages between Ethereum and Cosmos. My own open-source project.", `${portfolio}/projects/tessera`],
] as const;

export const jobs = [
  ["Associate Software Engineer", "Funavry Technologies, Islamabad", "January 2026 to now"],
  ["Business Automation and Full-Stack Developer", "Workzap, remote contract", "August to December 2025"],
  ["Data Visualization Intern", "Excelerate, remote", "August to September 2025"],
] as const;

export const papers = {
  cv: `${portfolio}/docs/Abdul_Sami_Bin_Anwar_CV.pdf`,
  resume: `${portfolio}/docs/Abdul_Sami_Bin_Anwar_Resume.pdf`,
};
