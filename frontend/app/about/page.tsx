import type { Metadata } from "next";
import Link from "next/link";
import { Footer } from "@/components/Footer";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";

export const metadata: Metadata = { title: "How it works" };

const STEPS = [
  ["Profile", "Code reads the file and works out column types, date formats and basic statistics."],
  ["Write code", "The language model sees that profile and a few sample rows, and writes a short pandas program."],
  ["Run in the sandbox", "The program is checked, then runs with no network and no access to your files."],
  ["Check", "Code puts back filters that a follow-up lost, and looks for errors and empty results. The model gets the reason and tries again, at most 3 tries."],
  ["Answer", "The model puts the result into words. Code checks every number in the text, and works out itself when a series over time rose or fell."],
];
const LAYERS = [
  ["Code check", "Only an allowed list of Python is accepted: pandas, numpy and a few safe modules. No file, network or system access."],
  ["bubblewrap", "The program runs in its own Linux container without network, home folder or secrets. It sees one read-only copy of the file."],
  ["Limits", "10 seconds, 1 GB of memory, limited processes, files and output, set with Linux rlimits. Where systemd is available, a cgroup caps the memory of the whole container too."],
  ["Plain results", "Only text comes back, never program objects: JSON up to 1 MB, or CSV up to 20 MB for a full download."],
];
const SCORES = [
  { score: "40/40", name: "Development questions", note: "Single questions in English, Hindi and Bengali. DataMate was improved with this set, so a high score is expected. The first run was 39/40." },
  { score: "14/16", name: "Follow-up questions, before a fix", note: "The model twice forgot the year from the question before. Code now restores lost filters, which gives 16/16 on the same questions. That is not a fresh test." },
  { score: "17/18", name: "Held-out questions, run once", note: "Never used for tuning. The one failure was a sandbox bug. It is fixed, but the score stays as measured." },
  { score: "19/20", name: "Second held-out set, run once", note: "Single questions about messy, fictional data, asked to the final version. The one failure is a reference answer that was too strict. The score stays as measured." },
  { score: "4/5", name: "Held-out conversations, run once", note: "Every turn must be right (12 of 15 were). In the failed one, different spellings of a town were not added together, so the total was too low. This is fixed now; the score stays as measured." },
];
const STACK = [
  ["Agent", "Python, LangGraph, pandas"], ["Model", "gpt-oss-120b on Groq"], ["Sandbox", "Python AST check, bubblewrap, rlimits, cgroups"],
  ["API", "FastAPI, server-sent events"], ["Storage", "MongoDB"], ["Page", "Next.js, TypeScript, Tailwind CSS, Plotly"],
];
const LIMITS = [
  "It answers from one file or sheet at a time and can't join files.",
  "The number check proves that a number was computed. It can't prove that the question was understood correctly, so the filters and the code are shown. For an unusual condition the filter line points to the code, which is always complete.",
  "Names that differ only in upper/lower case or spaces are combined, with a note. Typing mistakes are not. Repeated rows are counted unless you ask otherwise.",
  "Files near 50 MB can hit the 10-second limit. The page shows at most 200 rows of a result; the CSV has all of them, up to 20 MB.",
  "It is built for one person on one computer. There is no login.",
  "Column names, a few sample rows and small results are sent to Groq. The free plan has daily and per-minute limits.",
];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-6 border-t border-line py-10 md:py-14">
      <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

export default function About() {
  return (
    <div className="mx-auto max-w-5xl px-4 md:px-8">
      <header className="flex h-16 items-center gap-3">
        <Link href="/" aria-label="DataMate, start page" className="flex rounded-md"><Logo /></Link>
        <span className="flex-1" />
        <Link href="/" className="inline-flex h-9 items-center rounded-md bg-accent px-3 text-sm font-medium text-on-accent hover:opacity-90 pointer-coarse:h-11">Open DataMate</Link>
        <ThemeToggle />
      </header>
      <main>
        <div className="space-y-4 py-10 md:py-16">
          <h1 className="max-w-[20ch] text-4xl font-semibold tracking-tight text-balance md:text-5xl">Every number comes from code that ran</h1>
          <p className="max-w-[62ch] text-lg text-soft">
            DataMate answers questions about a CSV or Excel file in English, Hindi and Bengali. The language model writes the code but never does
            the arithmetic, and it never sees the whole file.
          </p>
        </div>

        <Section title="From question to answer">
          <ol className="grid gap-6 md:grid-cols-5 md:gap-0">
            {STEPS.map(([name, text], i) => (
              <li key={name} className="relative pl-7 md:pt-7 md:pr-5 md:pl-0">
                <span aria-hidden className="absolute top-1.5 left-0 size-3 rounded-full bg-accent md:top-0" />
                {i < STEPS.length - 1 && <span aria-hidden className="absolute top-5 -bottom-6 left-[5px] w-0.5 bg-line md:top-[5px] md:right-0 md:bottom-auto md:left-3 md:h-0.5 md:w-auto" />}
                <h3 className="font-semibold">{name}</h3>
                <p className="mt-1 text-sm text-soft">{text}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Section title="What keeps the code contained">
          <p className="max-w-[62ch] text-soft">Code written by a model is untrusted. It has to pass each layer, and if the container is not available, nothing runs.</p>
          <dl className="divide-y divide-line border-t border-line">
            {LAYERS.map(([name, text]) => (
              <div key={name} className="grid gap-1 py-4 md:grid-cols-[12rem_1fr] md:gap-6"><dt className="font-semibold">{name}</dt><dd className="text-soft">{text}</dd></div>
            ))}
          </dl>
        </Section>

        <Section title="How well it does">
          <dl className="grid gap-8 sm:grid-cols-2 md:grid-cols-3">
            {SCORES.map((s) => (
              <div key={s.name} className="flex flex-col gap-2">
                <dt className="order-2 font-semibold">{s.name}</dt>
                <dd className="order-1 text-4xl font-semibold tracking-tight tabular-nums">{s.score}</dd>
                <dd className="order-3 text-sm text-soft">{s.note}</dd>
              </div>
            ))}
          </dl>
          <div className="max-w-[70ch] space-y-3 text-soft">
            <p>These sets are small. For 19/20, the 95% interval runs from about 76% to 99%, and for 4/5 from 38% to 96%. One file of the first held-out set comes from the same shop as the development data.</p>
            <p>After the second set, two things were fixed: different spellings of one name are now combined, and the filter line names date ranges it used to miss. The scores above are from before these fixes and stay as they are.</p>
            <p>The questions were drafted with the AI coding assistant that also helped to build DataMate, not by outside users.</p>
          </div>
        </Section>

        <Section title="Limitations">
          <ul className="max-w-[70ch] list-disc space-y-2 pl-5 text-soft marker:text-accent">{LIMITS.map((l) => <li key={l}>{l}</li>)}</ul>
        </Section>

        <Section title="Built with">
          <dl className="grid gap-x-8 gap-y-5 sm:grid-cols-2 md:grid-cols-3">
            {STACK.map(([name, text]) => <div key={name}><dt className="text-sm text-soft">{name}</dt><dd className="font-medium">{text}</dd></div>)}
          </dl>
        </Section>
      </main>
      <Footer />
    </div>
  );
}
