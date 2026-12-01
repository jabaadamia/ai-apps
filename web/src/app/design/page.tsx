import type { Metadata } from "next";
import { Button } from "@/components/button";
import { Logo } from "@/components/logo";
import { Tag } from "@/components/tag";
import { TopBar } from "@/components/top-bar";

export const metadata: Metadata = { title: "Design · MockMate" };

const SWATCHES: Array<[string, string, string]> = [
  ["base", "bg/base", "bg-base"],
  ["raised", "bg/raised", "bg-raised"],
  ["sunken", "bg/sunken", "bg-sunken"],
  ["line-strong", "line/strong", "bg-line-strong"],
  ["fg", "text/primary", "bg-fg"],
  ["fg-muted", "text/secondary", "bg-fg-muted"],
  ["fg-subtle", "text/tertiary", "bg-fg-subtle"],
  ["ember", "accent/ember", "bg-ember"],
  ["pass", "signal/pass", "bg-pass"],
  ["fail", "signal/fail", "bg-fail"],
];

function Label({ children }: { children: React.ReactNode }) {
  return <p className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">{children}</p>;
}

/** The living style guide: the Figma "Components v2" section, rendered from code. */
export default function DesignPage() {
  return (
    <>
      <TopBar />
      <main className="mx-auto flex w-full max-w-[1280px] flex-col gap-14 px-10 py-16">
        <section className="flex flex-col gap-3">
          <Label>Design foundation · Quiet room</Label>
          <h1 className="font-serif text-[64px] leading-[66px]">The MockMate interface</h1>
          <p className="max-w-[560px] text-[15px] leading-6 text-fg-muted">
            Dark, calm and serious. One ember accent for live things, hairlines instead of glowing cards, Instrument Serif
            only for hero moments.
          </p>
        </section>

        <section className="flex flex-col gap-5 border-t border-line pt-8">
          <Label>Logo</Label>
          <Logo />
        </section>

        <section className="flex flex-col gap-5 border-t border-line pt-8">
          <Label>Buttons</Label>
          <div className="flex items-center gap-3">
            <Button variant="primary">Begin interview →</Button>
            <Button variant="secondary">Download JSON</Button>
            <Button variant="ghost">Share</Button>
            <Button variant="primary" disabled>
              Disabled
            </Button>
          </div>
        </section>

        <section className="flex flex-col gap-5 border-t border-line pt-8">
          <Label>Tags</Label>
          <div className="flex items-center gap-3">
            <Tag>Medium</Tag>
            <Tag tone="ember">Q2 / 3</Tag>
            <Tag tone="pass">Solved</Tag>
            <Tag tone="fail">Wrong answer</Tag>
          </div>
        </section>

        <section className="flex flex-col gap-5 border-t border-line pt-8">
          <Label>Type</Label>
          <p className="font-serif text-[44px] leading-[48px]">Instrument Serif, for hero moments only</p>
          <p className="text-xl font-medium tracking-[-0.01em]">Geist Medium, section titles</p>
          <p className="text-[15px] leading-6 text-fg-muted">Geist Regular, interface and body text at 14 to 17 px.</p>
          <p className="font-mono text-xs uppercase tracking-[0.04em] text-fg-subtle">Geist Mono, code, labels, numbers</p>
        </section>

        <section className="flex flex-col gap-5 border-t border-line pt-8">
          <Label>Colour</Label>
          <div className="grid grid-cols-5 gap-4">
            {SWATCHES.map(([name, figma, swatch]) => (
              <div key={name} className="flex flex-col gap-2">
                <div className={`h-14 rounded-[3px] border border-line-strong ${swatch}`} />
                <p className="text-sm">{name}</p>
                <p className="font-mono text-[11px] text-fg-subtle">{figma}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </>
  );
}
