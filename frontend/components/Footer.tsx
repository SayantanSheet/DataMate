import Link from "next/link";
import { AUTHOR, GITHUB } from "@/lib/site";

export function Footer() {
  return (
    <footer className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line py-5 text-sm text-soft">
      <span>Built by {AUTHOR}</span>
      <a href={GITHUB} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4 hover:text-ink">GitHub</a>
      <Link href="/about" className="underline underline-offset-4 hover:text-ink">How it works</Link>
    </footer>
  );
}
