import { Label } from "@/components/label";
import { SetupForm } from "@/components/setup-form";
import { SiteFooter } from "@/components/site-footer";
import { TopBar } from "@/components/top-bar";

const FACTS = [
  ["30", "minutes, timed like the real thing"],
  ["6", "hidden tests per coding question"],
  ["4", "rubric dimensions in the report"],
] as const;

/** 01 · Session start. */
export default function SessionStart() {
  return (
    <>
      <TopBar active="practice" />
      <main className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 items-start gap-12 px-6 pb-16 pt-10 sm:px-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,560px)] lg:gap-14 lg:px-16 lg:pt-12 xl:grid-cols-[minmax(0,560px)_580px] xl:justify-between xl:px-20">
        <section className="flex flex-col gap-8 pt-2 lg:pt-5">
          <div className="flex items-center gap-2.5">
            <span aria-hidden className="size-1.5 rounded-full bg-ember" />
            <Label tone="muted">New session · coding &amp; OOP design · about 30 min</Label>
          </div>
          <h1 className="font-serif text-[52px] leading-[54px] tracking-[-0.01em] sm:text-[68px] sm:leading-[70px] xl:text-[82px] xl:leading-[82px]">
            Practice the <em>interview</em>, not just the problem.
          </h1>
          <p className="max-w-[520px] text-[17px] leading-7 text-fg-muted">
            A calm, exacting interviewer that asks follow-ups, nudges with hints instead of answers, runs your code against
            hidden tests, and ends with an honest rubric.
          </p>
          <figure className="flex max-w-[520px] flex-col gap-2.5 border-l-2 border-ember/70 pl-5">
            <Label>The interviewer, at the start</Label>
            <blockquote className="text-xl leading-[30px]">“Walk me through your approach before you write any code.”</blockquote>
          </figure>
          <dl className="grid grid-cols-3 gap-4 pt-1">
            {FACTS.map(([value, label], i) => (
              <div key={value} className={i > 0 ? "flex flex-col gap-1 border-l border-line pl-4 sm:pl-5" : "flex flex-col gap-1"}>
                <dt className="sr-only">{label}</dt>
                <dd className="text-[32px] font-light leading-[36px] tracking-[-0.02em] sm:text-[35px] sm:leading-[39px]">
                  {value}
                </dd>
                <dd aria-hidden className="max-w-[150px] text-[13px] leading-[19px] text-fg-subtle">
                  {label}
                </dd>
              </div>
            ))}
          </dl>
        </section>
        <SetupForm />
      </main>
      <SiteFooter />
    </>
  );
}
