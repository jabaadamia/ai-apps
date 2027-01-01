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
      <main className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 items-start gap-10 px-4 pb-14 pt-8 sm:gap-12 sm:px-10 sm:pb-16 sm:pt-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,560px)] lg:gap-14 lg:px-16 lg:pt-12 xl:grid-cols-[minmax(0,560px)_580px] xl:justify-between xl:px-20">
        <section className="flex flex-col gap-6 pt-1 sm:gap-8 sm:pt-2 lg:pt-5">
          <div className="flex items-center gap-2.5">
            <span aria-hidden className="size-1.5 rounded-full bg-ember" />
            <Label tone="muted">New session · coding &amp; OOP design · about 30 min</Label>
          </div>
          <h1 className="font-serif text-[40px] leading-[44px] tracking-[-0.01em] sm:text-[64px] sm:leading-[68px] xl:text-[82px] xl:leading-[82px]">
            Practice the <em>interview</em>, not just the problem.
          </h1>
          <p className="max-w-[520px] text-[15px] leading-6 text-fg-muted sm:text-[17px] sm:leading-7">
            A calm, exacting interviewer that asks follow-ups, nudges with hints instead of answers, runs your code against
            hidden tests, and ends with an honest rubric.
          </p>
          <figure className="flex max-w-[520px] flex-col gap-2 border-l-2 border-ember/70 pl-4 sm:gap-2.5 sm:pl-5">
            <Label>The interviewer, at the start</Label>
            <blockquote className="text-lg leading-7 sm:text-xl sm:leading-[30px]">“Walk me through your approach before you write any code.”</blockquote>
          </figure>
          <dl className="grid grid-cols-3 gap-3 pt-1 sm:gap-4">
            {FACTS.map(([value, label], i) => (
              <div key={value} className={i > 0 ? "flex flex-col gap-1 border-l border-line pl-3 sm:pl-5" : "flex flex-col gap-1"}>
                <dt className="sr-only">{label}</dt>
                <dd className="text-[26px] font-light leading-[30px] tracking-[-0.02em] sm:text-[35px] sm:leading-[39px]">
                  {value}
                </dd>
                <dd aria-hidden className="max-w-[150px] text-xs leading-[17px] text-fg-subtle sm:text-[13px] sm:leading-[19px]">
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
