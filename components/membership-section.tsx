import { Check } from "lucide-react"

const plans = [
  {
    name: "Monthly",
    price: "$49",
    period: "/month",
    description: "Perfect for trying the method",
    features: [
      "Full class library access",
      "New classes weekly",
      "Mobile & TV apps",
      "Progress tracking",
      "Cancel anytime",
    ],
    highlighted: false,
  },
  {
    name: "Annual",
    price: "$399",
    period: "/year",
    description: "Best value for committed practitioners",
    features: [
      "Everything in Monthly",
      "2 months free",
      "Priority new releases",
      "Exclusive workshops",
      "1-on-1 form review monthly",
      "Private community access",
    ],
    highlighted: true,
    badge: "Most Popular",
  },
  {
    name: "Founding Member",
    price: "$999",
    period: "lifetime",
    description: "For true devotees of the craft",
    features: [
      "Everything in Annual",
      "Lifetime access",
      "All future content included",
      "Quarterly live sessions with Johnny",
      "Personal program design",
      "VIP retreat invitations",
    ],
    highlighted: false,
    badge: "Limited",
  },
]

export function MembershipSection() {
  return (
    <section id="membership" className="relative py-24 md:py-32 px-6 bg-white/10">
      <div className="max-w-7xl mx-auto">
        <div className="text-center mb-16">
          <div className="flex items-center justify-center gap-5 mb-6">
            <div className="w-20 h-px bg-primary" />
            <span className="font-sans text-xs uppercase tracking-[0.28em] text-accent">
              Membership
            </span>
            <div className="w-20 h-px bg-primary" />
          </div>

          <h2 className="text-4xl md:text-5xl lg:text-6xl font-light tracking-[-0.04em] text-accent font-serif mb-6 text-balance">
            Begin your transformation
          </h2>
          
          <p className="font-sans text-lg text-foreground max-w-2xl mx-auto leading-8">
            Choose the membership that fits your journey. All plans include full access to our growing library of intelligent movement classes.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-6 lg:gap-8">
          {plans.map((plan) => (
            <div 
              key={plan.name}
              className={`relative border rounded-3xl p-8 transition-all duration-300 ${
                plan.highlighted 
                  ? "border-primary bg-white/25 shadow-[0_24px_75px_rgba(184,155,94,0.15)] scale-[1.02]" 
                  : "border-primary/25 bg-white/15 hover:bg-white/20"
              }`}
            >
              {plan.badge && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2">
                  <span className="inline-block bg-primary text-primary-foreground px-4 py-1 rounded-full text-xs uppercase tracking-wider font-sans">
                    {plan.badge}
                  </span>
                </div>
              )}

              <div className="text-center mb-8">
                <h3 className="font-serif text-2xl text-accent mb-2">
                  {plan.name}
                </h3>
                <p className="font-sans text-sm text-foreground/70 mb-4">
                  {plan.description}
                </p>
                <div className="flex items-baseline justify-center gap-1">
                  <span className="text-4xl md:text-5xl font-serif text-primary">
                    {plan.price}
                  </span>
                  <span className="font-sans text-sm text-foreground/60">
                    {plan.period}
                  </span>
                </div>
              </div>

              <ul className="space-y-4 mb-8">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-3">
                    <div className="w-5 h-5 rounded-full bg-primary/20 flex items-center justify-center shrink-0 mt-0.5">
                      <Check className="w-3 h-3 text-primary" />
                    </div>
                    <span className="font-sans text-sm text-foreground">
                      {feature}
                    </span>
                  </li>
                ))}
              </ul>

              <button 
                className={`w-full py-4 rounded-full font-sans text-xs uppercase tracking-[0.18em] transition-all duration-200 ${
                  plan.highlighted
                    ? "bg-primary text-primary-foreground shadow-[0_10px_30px_rgba(121,92,35,0.22)] hover:translate-y-[-2px] hover:shadow-[0_14px_38px_rgba(121,92,35,0.28)]"
                    : "border border-primary/45 text-accent hover:bg-white/25"
                }`}
              >
                Get Started
              </button>
            </div>
          ))}
        </div>

        <p className="text-center font-sans text-sm text-foreground/60 mt-12">
          All memberships include a 14-day money-back guarantee. No questions asked.
        </p>
      </div>
    </section>
  )
}
