import { Button } from "@/components/button";
import { TopBar } from "@/components/top-bar";

/** Placeholder until the Session start screen lands in the screens pull request. */
export default function Home() {
  return (
    <>
      <TopBar active="practice" />
      <main className="flex flex-1 flex-col items-start justify-center gap-6 px-20">
        <p className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Foundation in place</p>
        <h1 className="max-w-[640px] font-serif text-[72px] leading-[72px]">
          Practice the <em>interview</em>, not just the problem.
        </h1>
        <p className="max-w-[520px] text-[17px] leading-7 text-fg-muted">
          The screens arrive next. The tokens, fonts and components they are built from are here.
        </p>
        <Button href="/design" variant="primary">
          See the design foundation →
        </Button>
      </main>
    </>
  );
}
