import { Target, Heart, Zap, RefreshCw } from "lucide-react"

const principles = [
  {
    icon: Target,
    title: "Precision",
    description: "Every movement is intentional. Quality over quantity, always.",
  },
  {
    icon: Heart,
    title: "Longevity",
    description: "Building a body that serves you for decades, not just seasons.",
  },
  {
    icon: Zap,
    title: "Intelligence",
    description: "Understanding why you move, not just how. Mind-body connection.",
  },
  {
    icon: RefreshCw,
    title: "Balance",
    description: "Strength meets flexibility. Power meets control. Effort meets ease.",
  },
]

export function MethodSection() {
  return (
    <section id="method" className="relative py-24 md:py-32 px-6 bg-white/10">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center gap-5 mb-6">
          <div className="w-20 h-px bg-primary" />
          <span className="font-sans text-xs uppercase tracking-[0.28em] text-accent">
            The Method
          </span>
        </div>

        <div className="grid lg:grid-cols-2 gap-16 lg:gap-24 items-start">
          <div>
            <h2 className="text-4xl md:text-5xl lg:text-6xl font-light tracking-[-0.04em] text-accent font-serif mb-8 text-balance">
              Movement refined through three decades
            </h2>
            
            <p className="font-sans text-lg text-foreground leading-8 mb-6">
              The Johnny Fitness Method combines classical Pilates principles with modern functional training, creating a system that builds real-world strength while maintaining elegance of movement.
            </p>
            
            <p className="font-sans text-base text-foreground/80 leading-7">
              Every class follows a structured progression: preparation, activation, challenge, and integration. This ensures your body is ready for each phase, maximizing results while minimizing risk.
            </p>
          </div>

          <div className="grid sm:grid-cols-2 gap-6">
            {principles.map((principle) => (
              <div 
                key={principle.title}
                className="group border border-primary/25 rounded-3xl p-8 bg-white/15 backdrop-blur-sm hover:bg-white/25 transition-all duration-300"
              >
                <div className="w-12 h-12 rounded-2xl bg-primary/10 flex items-center justify-center mb-6 group-hover:bg-primary/20 transition-colors">
                  <principle.icon className="w-6 h-6 text-primary" />
                </div>
                
                <h3 className="text-xl font-serif text-accent mb-3">
                  {principle.title}
                </h3>
                
                <p className="font-sans text-sm text-foreground leading-6">
                  {principle.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
