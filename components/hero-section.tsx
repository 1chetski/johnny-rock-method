import Image from "next/image"

export function HeroSection() {
  const proof = [
    "30 years in fitness and wellness",
    "Pilates, strength, mobility, cycling, TRX, kettlebells, and conditioning",
    "Luxury club and resort-level teaching experience",
  ]

  return (
    <section className="relative min-h-screen px-6 pt-32 pb-20 flex items-center">
      <div className="max-w-7xl mx-auto grid lg:grid-cols-[1fr_0.92fr] gap-16 lg:gap-24 items-center relative z-10">
        <div className="max-w-3xl">
          <div className="flex items-center gap-5 mb-9">
            <div className="w-20 h-px bg-primary" />
            <span className="font-sans text-xs uppercase tracking-[0.28em] text-accent">
              Premium Fitness &bull; Pilates &bull; Longevity
            </span>
          </div>

          <h1 className="text-4xl sm:text-5xl md:text-7xl lg:text-[5.5rem] xl:text-[6.9rem] leading-[0.9] font-light tracking-[-0.055em] mb-8 text-accent font-serif text-balance">
            Train with purpose.
            <br />
            Move with control.
            <br />
            Age with strength.
          </h1>

          <p className="font-sans text-lg md:text-xl leading-8 md:leading-9 text-foreground max-w-2xl mb-10">
            A premium online training experience created by Johnny Archer, bringing 30 years of fitness, Pilates, strength, mobility, and wellness expertise into clear, intelligent classes you can follow anywhere.
          </p>

          <div className="flex flex-col sm:flex-row gap-4 sm:gap-5 font-sans mb-12">
            <a 
              href="#membership"
              className="inline-flex items-center justify-center bg-primary text-primary-foreground px-8 sm:px-9 py-4 rounded-full uppercase tracking-[0.18em] text-xs shadow-[0_14px_38px_rgba(121,92,35,0.22)] hover:translate-y-[-3px] hover:shadow-[0_18px_45px_rgba(121,92,35,0.28)] transition-all duration-200"
            >
              Start Training With Johnny
            </a>
            <a 
              href="#method"
              className="inline-flex items-center justify-center border border-primary/45 text-accent px-8 sm:px-9 py-4 rounded-full uppercase tracking-[0.18em] text-xs hover:bg-white/35 transition-all duration-200"
            >
              Experience The Method
            </a>
          </div>

          <div className="grid sm:grid-cols-3 gap-4 font-sans">
            {proof.map((item) => (
              <div 
                key={item} 
                className="border border-primary/25 bg-white/20 backdrop-blur rounded-3xl p-5 text-sm leading-6 text-foreground"
              >
                {item}
              </div>
            ))}
          </div>
        </div>

        <div className="relative hidden lg:block">
          <div className="absolute -top-10 -right-10 w-64 h-64 rounded-full border border-primary/25" />
          <div className="absolute -bottom-16 -left-12 w-80 h-80 rounded-full bg-primary/12 blur-3xl" />
          <div className="relative aspect-[4/5] rounded-[8rem_8rem_2.5rem_2.5rem] overflow-hidden border border-primary/35 shadow-[0_24px_75px_rgba(66,84,62,0.18)]">
            <Image
              src="https://images.unsplash.com/photo-1599901860904-17e6ed7083a0?q=80&w=1400&auto=format&fit=crop"
              alt="Johnny Archer demonstrating a fitness pose"
              fill
              className="object-cover"
              priority
            />
          </div>
        </div>
      </div>
    </section>
  )
}
